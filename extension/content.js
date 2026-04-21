// Content script - runs on youtube.com/watch pages
// Handles subtitle overlay + Urdu audio dubbing (mutes original, plays Urdu in sync)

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

// ── DUBBING ────────────────────────────────────────────────────────────────

function startDubbing(audioUrl) {
  const video = document.querySelector("video");
  if (!video) return;

  stopDubbing();

  // Mute original video
  video.muted = true;
  isDubbing = true;

  // Create Urdu audio element
  urduAudio = new Audio(audioUrl);
  urduAudio.currentTime = video.currentTime;
  urduAudio.volume = 1.0;

  // Sync play/pause with video
  if (!video.paused) urduAudio.play();

  video.addEventListener("play",  onVideoPlay);
  video.addEventListener("pause", onVideoPause);
  video.addEventListener("seeked", onVideoSeeked);

  // Show dubbing indicator
  showDubbingBadge(true);
}

function stopDubbing() {
  const video = document.querySelector("video");
  if (video) {
    video.muted = false;
    video.removeEventListener("play",  onVideoPlay);
    video.removeEventListener("pause", onVideoPause);
    video.removeEventListener("seeked", onVideoSeeked);
  }
  if (urduAudio) {
    urduAudio.pause();
    urduAudio = null;
  }
  isDubbing = false;
  showDubbingBadge(false);
}

function onVideoPlay()  { if (urduAudio) urduAudio.play(); }
function onVideoPause() { if (urduAudio) urduAudio.pause(); }
function onVideoSeeked() {
  const video = document.querySelector("video");
  if (urduAudio && video) {
    urduAudio.currentTime = video.currentTime;
  }
}

// ── DUBBING BADGE ──────────────────────────────────────────────────────────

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
    backdrop-filter: blur(6px);
    box-shadow: 0 2px 12px rgba(0,0,0,0.4);
    pointer-events: none;
  `;
  document.body.appendChild(badge);
  // Auto-hide after 3 seconds
  setTimeout(() => { if (badge) badge.style.opacity = "0.4"; }, 3000);
}

// ── SUBTITLE OVERLAY ────────────────────────────────────────────────────────

function initSubtitleOverlay() {
  destroySubtitles(false);
  const player = document.querySelector("#movie_player") || document.querySelector(".html5-video-player");
  if (!player) return;

  subtitleEl = document.createElement("div");
  subtitleEl.id = "urdu-sub-overlay";
  subtitleEl.className = "urdu-sub-overlay";
  subtitleEl.setAttribute("dir", "rtl");
  player.appendChild(subtitleEl);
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
