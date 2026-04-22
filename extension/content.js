// Content script - runs on youtube.com/watch pages
// Handles subtitle overlay + Urdu audio dubbing

let subtitleEl = null;
let segments = [];
let syncInterval = null;
let urduAudio = null;
let isDubbing = false;

// ── MESSAGE HANDLER ────────────────────────────────────────────────────────

chrome.runtime.onMessage.addListener((msg) => {
  if (msg.type === "INJECT_SUBTITLES") {
    segments = msg.segments || [];
    initSubtitleOverlay();
    startSync();
  } else if (msg.type === "REMOVE_SUBTITLES") {
    destroySubtitles();
  } else if (msg.type === "START_DUBBING") {
    startDubbing(msg.audioUrl);
  } else if (msg.type === "STOP_DUBBING") {
    stopDubbing();
  }
});

// ── SUBTITLE OVERLAY ────────────────────────────────────────────────────────

function initSubtitleOverlay() {
  destroySubtitles(false);

  subtitleEl = document.createElement("div");
  subtitleEl.id = "urdu-sub-overlay";
  subtitleEl.style.cssText = `
    position: fixed;
    bottom: 120px;
    left: 50%;
    transform: translateX(-50%);
    z-index: 999999;
    max-width: 70%;
    text-align: center;
    font-family: 'Noto Nastaliq Urdu', serif;
    font-size: 22px;
    font-weight: 600;
    color: #ffffff;
    text-shadow: -2px -2px 0 #000, 2px -2px 0 #000, -2px 2px 0 #000, 2px 2px 0 #000;
    line-height: 1.8;
    direction: rtl;
    pointer-events: none;
    padding: 6px 16px;
    background: rgba(0,0,0,0.5);
    border-radius: 8px;
    opacity: 0;
    transition: opacity 0.15s ease;
  `;
  document.body.appendChild(subtitleEl);
}

function startSync() {
  if (syncInterval) clearInterval(syncInterval);
  syncInterval = setInterval(() => {
    const video = document.querySelector("video");
    if (!video || !subtitleEl) return;
    const t = video.currentTime;
    const seg = segments.find(s => t >= s.start && t <= s.end);
    if (seg && seg.urdu) {
      subtitleEl.textContent = seg.urdu;
      subtitleEl.style.opacity = "1";
    } else {
      subtitleEl.style.opacity = "0";
    }
  }, 100);
}

function destroySubtitles(stopSync = true) {
  if (subtitleEl) { subtitleEl.remove(); subtitleEl = null; }
  if (stopSync && syncInterval) { clearInterval(syncInterval); syncInterval = null; }
  segments = [];
}

// ── DUBBING ────────────────────────────────────────────────────────────────

function startDubbing(audioUrl) {
  const video = document.querySelector("video");
  if (!video) return;
  stopDubbing();

  video.muted = true;
  isDubbing = true;

  urduAudio = new Audio(audioUrl);
  urduAudio.currentTime = video.currentTime;
  urduAudio.volume = 1.0;
  if (!video.paused) urduAudio.play();

  video.addEventListener("play", onVideoPlay);
  video.addEventListener("pause", onVideoPause);
  video.addEventListener("seeked", onVideoSeeked);

  showDubbingBadge(true);
}

function stopDubbing() {
  const video = document.querySelector("video");
  if (video) {
    video.muted = false;
    video.removeEventListener("play", onVideoPlay);
    video.removeEventListener("pause", onVideoPause);
    video.removeEventListener("seeked", onVideoSeeked);
  }
  if (urduAudio) { urduAudio.pause(); urduAudio = null; }
  isDubbing = false;
  showDubbingBadge(false);
}

function onVideoPlay()  { if (urduAudio) urduAudio.play(); }
function onVideoPause() { if (urduAudio) urduAudio.pause(); }
function onVideoSeeked() {
  const video = document.querySelector("video");
  if (urduAudio && video) urduAudio.currentTime = video.currentTime;
}

function showDubbingBadge(show) {
  let badge = document.getElementById("urdu-dub-badge");
  if (!show) { if (badge) badge.remove(); return; }
  if (badge) return;
  badge = document.createElement("div");
  badge.id = "urdu-dub-badge";
  badge.textContent = "🎙️ اردو ڈبنگ فعال";
  badge.style.cssText = `
    position: fixed;
    top: 70px;
    right: 16px;
    z-index: 99999;
    background: rgba(192,57,43,0.92);
    color: #fff;
    font-family: 'Noto Nastaliq Urdu', serif;
    font-size: 13px;
    padding: 6px 14px;
    border-radius: 20px;
    direction: rtl;
    box-shadow: 0 2px 12px rgba(0,0,0,0.4);
    pointer-events: none;
  `;
  document.body.appendChild(badge);
  setTimeout(() => { if (badge) badge.style.opacity = "0.4"; }, 3000);
}
