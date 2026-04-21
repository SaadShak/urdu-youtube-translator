const API = "http://localhost:5000";

let currentJobId = null;
let pollInterval = null;
let currentResult = null;
let ttsOn = true;
let subOn = true;
let subActive = false;
let dubActive = false;

document.addEventListener("DOMContentLoaded", async () => {
  checkServer();
  detectURL();
  setupToggles();
  setupButtons();
});

async function checkServer() {
  const dot = document.getElementById("serverDot");
  const label = document.getElementById("serverStatus");
  try {
    const r = await fetch(`${API}/health`, { signal: AbortSignal.timeout(3000) });
    const data = await r.json();
    if (data.status === "ok") {
      dot.className = "status-dot ok";
      label.textContent = data.anthropic ? "Server connected ✓" : "Anthropic key missing";
      if (data.anthropic) enableTranslateIfReady();
    }
  } catch {
    dot.className = "status-dot err";
    label.textContent = "Server offline — start backend first";
  }
}

async function detectURL() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const display = document.getElementById("urlDisplay");
  if (tab?.url?.includes("youtube.com/watch")) {
    display.textContent = tab.url;
    display.className = "url-display has-url";
    enableTranslateIfReady();
  } else {
    display.textContent = "Open a YouTube video to translate";
    display.className = "url-display no-url";
    document.getElementById("translateBtn").disabled = true;
  }
}

function enableTranslateIfReady() {
  const display = document.getElementById("urlDisplay");
  const dot = document.getElementById("serverDot");
  if (display.classList.contains("has-url") && dot.classList.contains("ok")) {
    document.getElementById("translateBtn").disabled = false;
  }
}

function setupToggles() {
  document.getElementById("ttsToggle").addEventListener("click", () => {
    ttsOn = !ttsOn;
    document.getElementById("ttsToggle").className = `toggle ${ttsOn ? "on" : ""}`;
  });
  document.getElementById("subToggle").addEventListener("click", () => {
    subOn = !subOn;
    document.getElementById("subToggle").className = `toggle ${subOn ? "on" : ""}`;
  });
}

function setupButtons() {
  document.getElementById("translateBtn").addEventListener("click", startTranslation);
  document.getElementById("copyBtn").addEventListener("click", copyUrdu);
  document.getElementById("srtBtn").addEventListener("click", downloadSRT);
  document.getElementById("audioBtn").addEventListener("click", downloadAudio);
  document.getElementById("dubBtn").addEventListener("click", toggleDub);
  document.getElementById("subBtn").addEventListener("click", toggleSubtitles);
}

async function startTranslation() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const url = tab?.url;
  if (!url) return;

  showProgress(true);
  showResult(false);
  showError(null);
  setStep(0);
  dubActive = false;
  document.getElementById("translateBtn").disabled = true;

  try {
    const r = await fetch(`${API}/translate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url, tts: ttsOn })
    });
    const data = await r.json();
    if (data.error) throw new Error(data.error);
    currentJobId = data.job_id;
    pollStatus();
  } catch (e) {
    showError(e.message);
    showProgress(false);
    document.getElementById("translateBtn").disabled = false;
  }
}

function pollStatus() {
  if (pollInterval) clearInterval(pollInterval);
  pollInterval = setInterval(async () => {
    if (!currentJobId) return;
    try {
      const r = await fetch(`${API}/status/${currentJobId}`);
      const job = await r.json();
      updateProgress(job);
      if (job.status === "done") {
        clearInterval(pollInterval);
        currentResult = job.result;
        showTranslationResult(job.result);
      } else if (job.status === "error") {
        clearInterval(pollInterval);
        showError(job.error || "Translation failed");
        showProgress(false);
        document.getElementById("translateBtn").disabled = false;
      }
    } catch {}
  }, 1200);
}

function updateProgress(job) {
  document.getElementById("progressMsg").textContent = job.message || "Processing...";
  document.getElementById("progressPct").textContent = `${job.progress}%`;
  document.getElementById("progressFill").style.width = `${job.progress}%`;
  const statusMap = { downloading: 1, transcribing: 2, translating: 3, subtitles: 4, tts: 4, done: 4 };
  setStep(statusMap[job.status] || 0);
}

function setStep(active) {
  ["s1","s2","s3","s4"].forEach((id, i) => {
    const el = document.getElementById(id);
    if (i + 1 < active) el.className = "step done";
    else if (i + 1 === active) el.className = "step active";
    else el.className = "step";
  });
}

function showTranslationResult(result) {
  document.getElementById("urduText").textContent = result.urdu_text;
  document.getElementById("langBadge").textContent = `FROM: ${result.source_language?.toUpperCase()}`;
  document.getElementById("wordBadge").textContent = `${result.urdu_text.split(/\s+/).length} WORDS`;

  // Show audio + dub buttons if TTS was generated
  if (result.has_tts) {
    document.getElementById("audioBtn").style.display = "block";
    document.getElementById("dubBtn").style.display = "block";
  }

  showProgress(false);
  showResult(true);
  document.getElementById("translateBtn").disabled = false;
  document.getElementById("translateBtn").textContent = "↺ Translate Again";

  if (subOn && result.segments?.length) injectSubtitles(result.segments);
}

function copyUrdu() {
  if (!currentResult) return;
  navigator.clipboard.writeText(currentResult.urdu_text);
  const btn = document.getElementById("copyBtn");
  btn.textContent = "✓ Copied!";
  setTimeout(() => btn.textContent = "📋 Copy", 2000);
}

function downloadSRT() {
  if (!currentJobId) return;
  chrome.tabs.create({ url: `${API}/srt/${currentJobId}` });
}

function downloadAudio() {
  if (!currentJobId) return;
  chrome.tabs.create({ url: `${API}/audio/${currentJobId}` });
}

async function toggleDub() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.id || !currentJobId) return;
  const btn = document.getElementById("dubBtn");

  if (dubActive) {
    chrome.tabs.sendMessage(tab.id, { type: "STOP_DUBBING" });
    btn.className = "btn-sm";
    btn.textContent = "🎙️ Dub";
    dubActive = false;
  } else {
    const audioUrl = `${API}/audio/${currentJobId}`;
    chrome.tabs.sendMessage(tab.id, { type: "START_DUBBING", audioUrl });
    btn.className = "btn-sm active-sub";
    btn.textContent = "⏹ Stop Dub";
    dubActive = true;
  }
}

async function toggleSubtitles() {
  if (!currentResult?.segments) return;
  const btn = document.getElementById("subBtn");
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.id) return;

  if (subActive) {
    chrome.tabs.sendMessage(tab.id, { type: "REMOVE_SUBTITLES" });
    btn.className = "btn-sm";
    btn.textContent = "💬 Subtitles";
    subActive = false;
  } else {
    chrome.tabs.sendMessage(tab.id, { type: "INJECT_SUBTITLES", segments: currentResult.segments });
    btn.className = "btn-sm active-sub";
    btn.textContent = "✕ Hide Subs";
    subActive = true;
  }
}

async function injectSubtitles(segments) {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.id) return;
  subActive = true;
  document.getElementById("subBtn").className = "btn-sm active-sub";
  document.getElementById("subBtn").textContent = "✕ Hide Subs";
  chrome.tabs.sendMessage(tab.id, { type: "INJECT_SUBTITLES", segments });
}

function showProgress(visible) {
  document.getElementById("progressSection").className = `progress-section ${visible ? "visible" : ""}`;
}

function showResult(visible) {
  document.getElementById("resultSection").className = `result-section ${visible ? "visible" : ""}`;
}

function showError(msg) {
  const box = document.getElementById("errorBox");
  if (msg) { box.textContent = `⚠ ${msg}`; box.className = "error-box visible"; }
  else { box.className = "error-box"; }
}
