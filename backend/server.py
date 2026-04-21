"""
Urdu Translator Backend
Pipeline: YouTube URL → yt-dlp (audio) → Whisper (transcription) → Claude (translation) → Urdu text + TTS
"""

import os
import uuid
import json
import subprocess
import tempfile
import threading
import time
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import requests

app = Flask(__name__)
CORS(app)

# ── CONFIG ──────────────────────────────────────────────────────────────────
OPENAI_API_KEY  = os.getenv("OPENAI_API_KEY", "")   # for Whisper + TTS
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "") # for translation

JOBS = {}  # in-memory job store: { job_id: { status, progress, result, error } }
AUDIO_DIR = tempfile.mkdtemp(prefix="urdu_audio_")

# ── HELPERS ──────────────────────────────────────────────────────────────────

def update_job(job_id, **kwargs):
    JOBS[job_id].update(kwargs)

def download_audio(url, output_path):
    """Download audio from YouTube using yt-dlp"""
    cmd = [
        "yt-dlp",
        "--extract-audio",
        "--audio-format", "mp3",
        "--audio-quality", "0",
        "--output", output_path,
        "--no-playlist",
        "--quiet",
        url
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        raise RuntimeError(f"yt-dlp error: {result.stderr}")
    return output_path

def transcribe_audio(audio_path):
    """Transcribe audio using OpenAI Whisper API"""
    if not OPENAI_API_KEY:
        raise RuntimeError("OPENAI_API_KEY not set")
    
    with open(audio_path, "rb") as f:
        response = requests.post(
            "https://api.openai.com/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {OPENAI_API_KEY}"},
            files={"file": (os.path.basename(audio_path), f, "audio/mpeg")},
            data={
                "model": "whisper-1",
                "response_format": "verbose_json",  # includes segments with timestamps
                "timestamp_granularities[]": "segment"
            },
            timeout=300
        )
    
    if response.status_code != 200:
        raise RuntimeError(f"Whisper API error: {response.text}")
    
    data = response.json()
    return {
        "text": data.get("text", ""),
        "language": data.get("language", "unknown"),
        "segments": data.get("segments", [])
    }

def translate_to_urdu(text, source_language="auto"):
    """Translate text to Urdu using Claude API"""
    if not ANTHROPIC_API_KEY:
        raise RuntimeError("ANTHROPIC_API_KEY not set")
    
    response = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": ANTHROPIC_API_KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json"
        },
        json={
            "model": "claude-sonnet-4-20250514",
            "max_tokens": 8192,
            "messages": [{
                "role": "user",
                "content": f"""Translate the following text to Urdu. 

Rules:
- Use natural, conversational Urdu (not overly formal)
- Preserve the speaker's tone and style
- Keep technical terms in English where appropriate (e.g., "AI", "software")
- Return ONLY the Urdu translation, nothing else
- Use Nastaliq script (standard Urdu)

Source language: {source_language}

Text to translate:
{text}"""
            }]
        },
        timeout=120
    )
    
    if response.status_code != 200:
        raise RuntimeError(f"Claude API error: {response.text}")
    
    return response.json()["content"][0]["text"]

def translate_segments(segments, source_language):
    """Translate individual segments for subtitle sync"""
    if not ANTHROPIC_API_KEY or not segments:
        return []
    
    # Batch translate all segments in one call for efficiency
    segments_text = "\n".join([
        f"[{i}] {seg.get('text', '').strip()}" 
        for i, seg in enumerate(segments)
    ])
    
    response = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": ANTHROPIC_API_KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json"
        },
        json={
            "model": "claude-sonnet-4-20250514",
            "max_tokens": 8192,
            "messages": [{
                "role": "user",
                "content": f"""Translate each numbered segment to Urdu. Keep the same numbering format [N].
Return ONLY the translated segments, one per line, in format: [N] translated_text

Source language: {source_language}

Segments:
{segments_text}"""
            }]
        },
        timeout=120
    )
    
    if response.status_code != 200:
        return []
    
    translated_text = response.json()["content"][0]["text"]
    translated_map = {}
    
    for line in translated_text.strip().split("\n"):
        line = line.strip()
        if line.startswith("[") and "]" in line:
            try:
                idx = int(line[1:line.index("]")])
                text = line[line.index("]")+1:].strip()
                translated_map[idx] = text
            except:
                pass
    
    result = []
    for i, seg in enumerate(segments):
        result.append({
            "start": seg.get("start", 0),
            "end": seg.get("end", 0),
            "original": seg.get("text", "").strip(),
            "urdu": translated_map.get(i, "")
        })
    
    return result

def generate_tts(text, output_path):
    """Generate Urdu TTS using OpenAI TTS API"""
    if not OPENAI_API_KEY:
        return None
    
    response = requests.post(
        "https://api.openai.com/v1/audio/speech",
        headers={
            "Authorization": f"Bearer {OPENAI_API_KEY}",
            "Content-Type": "application/json"
        },
        json={
            "model": "tts-1",
            "input": text[:4096],  # API limit
            "voice": "onyx",       # Deep voice works best for Urdu
            "speed": 0.9           # Slightly slower for clarity
        },
        timeout=120
    )
    
    if response.status_code != 200:
        return None
    
    with open(output_path, "wb") as f:
        f.write(response.content)
    
    return output_path

def generate_srt(segments):
    """Generate SRT subtitle file from translated segments"""
    srt_lines = []
    for i, seg in enumerate(segments, 1):
        start = seg["start"]
        end = seg["end"]
        
        def fmt_time(t):
            h = int(t // 3600)
            m = int((t % 3600) // 60)
            s = int(t % 60)
            ms = int((t % 1) * 1000)
            return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
        
        srt_lines.append(f"{i}")
        srt_lines.append(f"{fmt_time(start)} --> {fmt_time(end)}")
        srt_lines.append(seg.get("urdu", seg.get("original", "")))
        srt_lines.append("")
    
    return "\n".join(srt_lines)

# ── PIPELINE ──────────────────────────────────────────────────────────────────

def run_pipeline(job_id, youtube_url, include_tts):
    try:
        job_dir = os.path.join(AUDIO_DIR, job_id)
        os.makedirs(job_dir, exist_ok=True)
        audio_path = os.path.join(job_dir, "audio.mp3")
        
        # Step 1: Download
        update_job(job_id, status="downloading", progress=10, message="Downloading audio from YouTube...")
        download_audio(youtube_url, os.path.join(job_dir, "audio"))
        
        # yt-dlp adds extension itself
        if not os.path.exists(audio_path):
            # find whatever was downloaded
            files = os.listdir(job_dir)
            if files:
                audio_path = os.path.join(job_dir, files[0])
            else:
                raise RuntimeError("Audio download failed - no file found")
        
        # Step 2: Transcribe
        update_job(job_id, status="transcribing", progress=35, message="Transcribing audio with Whisper...")
        transcription = transcribe_audio(audio_path)
        
        # Step 3: Translate full text
        update_job(job_id, status="translating", progress=60, message=f"Translating from {transcription['language']} to Urdu...")
        urdu_text = translate_to_urdu(transcription["text"], transcription["language"])
        
        # Step 4: Translate segments for subtitles
        update_job(job_id, status="subtitles", progress=75, message="Generating synced Urdu subtitles...")
        translated_segments = translate_segments(transcription["segments"], transcription["language"])
        srt_content = generate_srt(translated_segments)
        
        # Save SRT
        srt_path = os.path.join(job_dir, "subtitles.srt")
        with open(srt_path, "w", encoding="utf-8") as f:
            f.write(srt_content)
        
        # Step 5: TTS (optional)
        tts_path = None
        if include_tts:
            update_job(job_id, status="tts", progress=88, message="Generating Urdu voice...")
            tts_path = os.path.join(job_dir, "urdu_audio.mp3")
            tts_path = generate_tts(urdu_text, tts_path)
        
        # Cleanup source audio
        try:
            os.remove(audio_path)
        except:
            pass
        
        update_job(
            job_id,
            status="done",
            progress=100,
            message="Translation complete!",
            result={
                "original_text": transcription["text"],
                "urdu_text": urdu_text,
                "source_language": transcription["language"],
                "segments": translated_segments,
                "srt": srt_content,
                "has_tts": tts_path is not None,
                "job_id": job_id
            }
        )
        
    except Exception as e:
        update_job(job_id, status="error", progress=0, message=str(e), error=str(e))

# ── ROUTES ────────────────────────────────────────────────────────────────────

@app.route("/translate", methods=["POST"])
def translate():
    data = request.json
    url = data.get("url", "").strip()
    include_tts = data.get("tts", False)
    
    if not url:
        return jsonify({"error": "YouTube URL required"}), 400
    if not OPENAI_API_KEY:
        return jsonify({"error": "OPENAI_API_KEY not configured"}), 500
    if not ANTHROPIC_API_KEY:
        return jsonify({"error": "ANTHROPIC_API_KEY not configured"}), 500
    
    job_id = str(uuid.uuid4())[:8]
    JOBS[job_id] = {"status": "queued", "progress": 0, "message": "Starting...", "result": None, "error": None}
    
    thread = threading.Thread(target=run_pipeline, args=(job_id, url, include_tts))
    thread.daemon = True
    thread.start()
    
    return jsonify({"job_id": job_id})

@app.route("/status/<job_id>")
def status(job_id):
    job = JOBS.get(job_id)
    if not job:
        return jsonify({"error": "Job not found"}), 404
    return jsonify(job)

@app.route("/audio/<job_id>")
def get_audio(job_id):
    audio_path = os.path.join(AUDIO_DIR, job_id, "urdu_audio.mp3")
    if not os.path.exists(audio_path):
        return jsonify({"error": "Audio not found"}), 404
    return send_file(audio_path, mimetype="audio/mpeg")

@app.route("/srt/<job_id>")
def get_srt(job_id):
    srt_path = os.path.join(AUDIO_DIR, job_id, "subtitles.srt")
    if not os.path.exists(srt_path):
        return jsonify({"error": "SRT not found"}), 404
    return send_file(srt_path, mimetype="text/plain", as_attachment=True, download_name="urdu_subtitles.srt")

@app.route("/health")
def health():
    return jsonify({
        "status": "ok",
        "openai": bool(OPENAI_API_KEY),
        "anthropic": bool(ANTHROPIC_API_KEY)
    })

if __name__ == "__main__":
    print("🚀 Urdu Translator Backend running on http://localhost:5000")
    print(f"   OpenAI key:    {'✅' if OPENAI_API_KEY else '❌ NOT SET'}")
    print(f"   Anthropic key: {'✅' if ANTHROPIC_API_KEY else '❌ NOT SET'}")
    app.run(host="0.0.0.0", port=5000, debug=False)
