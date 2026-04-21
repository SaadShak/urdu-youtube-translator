# 🎙️ Urdu Translator — YouTube → اردو

Translate any YouTube video in any language into Urdu.
Full pipeline: Audio download → Whisper transcription → Claude translation → Synced subtitle overlay + optional Urdu TTS voice.

---

## What It Does

1. You open a YouTube video
2. Click the extension → hit Translate
3. It downloads the audio, transcribes it (Whisper), translates to Urdu (Claude)
4. Urdu subtitles appear synced on the video
5. Optional: Generate Urdu voice audio (TTS)

Works on **any language** — English, Arabic, Turkish, Hindi, Chinese, etc.

---

## Setup (One Time)

### 1. Install Python dependencies

```bash
pip install flask flask-cors yt-dlp openai requests
```

### 2. Set your API keys

```bash
export OPENAI_API_KEY=sk-...          # for Whisper (transcription) + TTS
export ANTHROPIC_API_KEY=sk-ant-...   # for Claude (translation)
```

Add these to your `~/.bashrc` or `~/.zshrc` to make permanent.

### 3. Start the backend server

```bash
bash start.sh
```

Server runs at `http://localhost:5000`. Keep this terminal open.

### 4. Load the Chrome Extension

1. Open Chrome → go to `chrome://extensions`
2. Enable **Developer Mode** (top right)
3. Click **Load unpacked**
4. Select the `extension/` folder

The extension icon appears in your toolbar.

---

## Usage

1. Go to any YouTube video
2. Click the 🎙️ extension icon
3. Toggle **Urdu Voice** on/off (TTS)
4. Click **▶ Translate to Urdu**
5. Wait ~1-3 min depending on video length
6. Urdu subtitles appear on video automatically
7. Use buttons to: Copy text / Download SRT / Play Urdu audio

---

## Cost Estimate Per Video

| Service | Cost |
|---------|------|
| Whisper transcription | ~$0.006/min of audio |
| Claude translation | ~$0.003-0.01 per video |
| OpenAI TTS (optional) | ~$0.015 per 1000 chars |
| **10-min video total** | **~$0.10-0.20** |

---

## Architecture

```
Chrome Extension (popup.js)
        │
        │ POST /translate
        ▼
Flask Backend (server.py)
        │
        ├── yt-dlp → downloads audio
        ├── OpenAI Whisper API → transcribes (any language)
        ├── Claude API → translates to Urdu (full + segments)
        ├── OpenAI TTS → generates Urdu voice (optional)
        └── Returns: urdu_text + timestamped segments + SRT
        │
        │ WebSocket polling
        ▼
Content Script (content.js)
        │
        └── Overlays synced Urdu subtitles on YouTube video
```

---

## Files

```
urdu-translator/
├── start.sh                    # Run this to start
├── backend/
│   └── server.py               # Flask API server
└── extension/
    ├── manifest.json           # Chrome extension config
    ├── popup.html              # Extension UI
    ├── popup.js                # UI logic + API calls
    ├── content.js              # Subtitle overlay on YouTube
    ├── subtitles.css           # Urdu subtitle styles
    ├── background.js           # Service worker
    └── icons/                  # Extension icons
```

---

## Limitations

- Videos must be publicly accessible (no age-restricted/private videos without login)
- TTS quality is decent but not human-level for Urdu
- Very long videos (>1hr) may take 5-10min to process
- yt-dlp must be kept updated: `pip install -U yt-dlp`

---

## Future (SaaS Version)

- Cloud hosting → share with others
- Credit-based billing ($5 = 10 videos)
- Better Urdu TTS via ElevenLabs custom voice
- Batch processing multiple videos
- Export as dubbed MP4

---

Built for Urdu content creators. Automate what others do manually.
