"""
Urdu Translator Backend
Pipeline: YouTube URL → yt-dlp → Whisper Large (GPU) → Claude → Urdu subtitles + Edge TTS
"""

import os, uuid, subprocess, tempfile, threading, shutil, asyncio
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import requests
import whisper
import torch

app = Flask(__name__)
CORS(app)

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
JOBS = {}
AUDIO_DIR = tempfile.mkdtemp(prefix="urdu_audio_")

# Use GPU if available, large model for best accuracy
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
MODEL_NAME = "large" if DEVICE == "cuda" else "base"
print(f"🖥️  Device: {DEVICE.upper()} {'✅ GPU Accelerated' if DEVICE == 'cuda' else '(CPU)'}")
print(f"Loading Whisper {MODEL_NAME} model...")
WHISPER_MODEL = whisper.load_model(MODEL_NAME, device=DEVICE)
print(f"✅ Whisper {MODEL_NAME} model ready on {DEVICE.upper()}")

def update_job(job_id, **kwargs):
    JOBS[job_id].update(kwargs)

def download_audio(url, output_path):
    ytdlp = (
        shutil.which("yt-dlp")
        or shutil.which("yt-dlp.exe")
        or r"C:\Users\saads\AppData\Local\Python\pythoncore-3.14-64\Scripts\yt-dlp.exe"
    )
    cmd = [ytdlp, "--extract-audio", "--audio-format", "mp3",
           "--audio-quality", "0", "--output", output_path,
           "--no-playlist", "--quiet", url]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        raise RuntimeError(f"yt-dlp error: {result.stderr}")

def transcribe_audio(audio_path):
    result = WHISPER_MODEL.transcribe(audio_path, verbose=False, fp16=(DEVICE=="cuda"))
    return {
        "text": result.get("text", ""),
        "language": result.get("language", "unknown"),
        "segments": result.get("segments", [])
    }

def translate_to_urdu(text, source_language="auto"):
    if not ANTHROPIC_API_KEY:
        raise RuntimeError("ANTHROPIC_API_KEY not set")
    response = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={"x-api-key": ANTHROPIC_API_KEY, "anthropic-version": "2023-06-01", "content-type": "application/json"},
        json={
            "model": "claude-sonnet-4-20250514",
            "max_tokens": 8192,
            "messages": [{"role": "user", "content": f"Translate to Urdu. Return ONLY the Urdu translation in Nastaliq script. Source language: {source_language}\n\nText:\n{text}"}]
        }, timeout=120
    )
    if response.status_code != 200:
        raise RuntimeError(f"Claude API error: {response.text}")
    return response.json()["content"][0]["text"]

def translate_segments(segments, source_language):
    if not ANTHROPIC_API_KEY or not segments:
        return []
    segments_text = "\n".join([f"[{i}] {s.get('text','').strip()}" for i, s in enumerate(segments)])
    response = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={"x-api-key": ANTHROPIC_API_KEY, "anthropic-version": "2023-06-01", "content-type": "application/json"},
        json={
            "model": "claude-sonnet-4-20250514",
            "max_tokens": 8192,
            "messages": [{"role": "user", "content": f"Translate each segment to Urdu. Return ONLY lines in format [N] urdu_text. Source: {source_language}\n\n{segments_text}"}]
        }, timeout=120
    )
    if response.status_code != 200:
        return []
    translated_map = {}
    for line in response.json()["content"][0]["text"].strip().split("\n"):
        line = line.strip()
        if line.startswith("[") and "]" in line:
            try:
                idx = int(line[1:line.index("]")])
                translated_map[idx] = line[line.index("]")+1:].strip()
            except: pass
    return [{"start": s.get("start", 0), "end": s.get("end", 0),
             "original": s.get("text", "").strip(), "urdu": translated_map.get(i, "")}
            for i, s in enumerate(segments)]

def generate_srt(segments):
    def fmt(t):
        h,m,s,ms = int(t//3600), int((t%3600)//60), int(t%60), int((t%1)*1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    lines = []
    for i, seg in enumerate(segments, 1):
        lines += [str(i), f"{fmt(seg['start'])} --> {fmt(seg['end'])}", seg.get("urdu", ""), ""]
    return "\n".join(lines)

def generate_tts_edge(text, output_path):
    try:
        import edge_tts
        async def _synthesize():
            communicate = edge_tts.Communicate(text, voice="ur-PK-AsadNeural", rate="-10%")
            await communicate.save(output_path)
        asyncio.run(_synthesize())
        return output_path if os.path.exists(output_path) else None
    except Exception as e:
        print(f"TTS error: {e}")
        return None

def run_pipeline(job_id, youtube_url, include_tts):
    try:
        job_dir = os.path.join(AUDIO_DIR, job_id)
        os.makedirs(job_dir, exist_ok=True)
        audio_base = os.path.join(job_dir, "audio")

        update_job(job_id, status="downloading", progress=10, message="Downloading audio from YouTube...")
        download_audio(youtube_url, audio_base)

        audio_path = audio_base + ".mp3"
        if not os.path.exists(audio_path):
            files = os.listdir(job_dir)
            if not files: raise RuntimeError("Audio download failed")
            audio_path = os.path.join(job_dir, files[0])

        update_job(job_id, status="transcribing", progress=30, message=f"Transcribing with Whisper {MODEL_NAME} on {DEVICE.upper()}...")
        transcription = transcribe_audio(audio_path)

        update_job(job_id, status="translating", progress=65, message=f"Translating from {transcription['language']} to Urdu...")
        urdu_text = translate_to_urdu(transcription["text"], transcription["language"])

        update_job(job_id, status="subtitles", progress=78, message="Generating synced subtitles...")
        segments = translate_segments(transcription["segments"], transcription["language"])
        srt = generate_srt(segments)

        with open(os.path.join(job_dir, "subtitles.srt"), "w", encoding="utf-8") as f:
            f.write(srt)

        tts_path = None
        if include_tts:
            update_job(job_id, status="tts", progress=88, message="Generating Urdu voice with Edge TTS...")
            tts_out = os.path.join(job_dir, "urdu_audio.mp3")
            tts_path = generate_tts_edge(urdu_text, tts_out)

        try: os.remove(audio_path)
        except: pass

        update_job(job_id, status="done", progress=100, message="Translation complete!",
            result={"original_text": transcription["text"], "urdu_text": urdu_text,
                    "source_language": transcription["language"], "segments": segments,
                    "srt": srt, "has_tts": tts_path is not None, "job_id": job_id})
    except Exception as e:
        update_job(job_id, status="error", progress=0, message=str(e), error=str(e))

@app.route("/translate", methods=["POST"])
def translate():
    data = request.json
    url = data.get("url", "").strip()
    include_tts = data.get("tts", True)
    if not url: return jsonify({"error": "YouTube URL required"}), 400
    if not ANTHROPIC_API_KEY: return jsonify({"error": "ANTHROPIC_API_KEY not configured"}), 500
    job_id = str(uuid.uuid4())[:8]
    JOBS[job_id] = {"status": "queued", "progress": 0, "message": "Starting...", "result": None, "error": None}
    threading.Thread(target=run_pipeline, args=(job_id, url, include_tts), daemon=True).start()
    return jsonify({"job_id": job_id})

@app.route("/status/<job_id>")
def status(job_id):
    job = JOBS.get(job_id)
    if not job: return jsonify({"error": "Job not found"}), 404
    return jsonify(job)

@app.route("/audio/<job_id>")
def get_audio(job_id):
    path = os.path.join(AUDIO_DIR, job_id, "urdu_audio.mp3")
    if not os.path.exists(path): return jsonify({"error": "Audio not found"}), 404
    return send_file(path, mimetype="audio/mpeg")

@app.route("/srt/<job_id>")
def get_srt(job_id):
    path = os.path.join(AUDIO_DIR, job_id, "subtitles.srt")
    if not os.path.exists(path): return jsonify({"error": "SRT not found"}), 404
    return send_file(path, mimetype="text/plain", as_attachment=True, download_name="urdu_subtitles.srt")

@app.route("/health")
def health():
    return jsonify({"status": "ok", "openai": True, "anthropic": bool(ANTHROPIC_API_KEY), "device": DEVICE, "model": MODEL_NAME})

def generate_ssl_cert():
    cert_file = "cert.pem"
    key_file = "key.pem"
    if not os.path.exists(cert_file):
        from OpenSSL import crypto
        k = crypto.PKey()
        k.generate_key(crypto.TYPE_RSA, 2048)
        cert = crypto.X509()
        cert.get_subject().CN = "localhost"
        cert.set_serial_number(1000)
        cert.gmtime_adj_notBefore(0)
        cert.gmtime_adj_notAfter(365*24*60*60)
        cert.set_issuer(cert.get_subject())
        cert.set_pubkey(k)
        cert.sign(k, 'sha256')
        with open(cert_file, "wb") as f:
            f.write(crypto.dump_certificate(crypto.FILETYPE_PEM, cert))
        with open(key_file, "wb") as f:
            f.write(crypto.dump_privatekey(crypto.FILETYPE_PEM, k))
        print("✅ SSL certificate generated")
    return cert_file, key_file

if __name__ == "__main__":
    cert_file, key_file = generate_ssl_cert()
    print("🚀 Urdu Translator running on https://localhost:5000")
    print(f"   Whisper {MODEL_NAME}: ✅ {DEVICE.upper()}")
    print(f"   TTS:           ✅ Edge TTS (free)")
    print(f"   Anthropic key: {'✅' if ANTHROPIC_API_KEY else '❌ NOT SET'}")
    app.run(host="0.0.0.0", port=5000, debug=False, ssl_context=(cert_file, key_file))
