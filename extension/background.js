chrome.runtime.onInstalled.addListener(() => {
  chrome.sidePanel.setOptions({ path: "popup.html", enabled: true });
});

chrome.action.onClicked.addListener(async (tab) => {
  await chrome.sidePanel.open({ windowId: tab.windowId });
});

// Bridge messages from side panel to content script
chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg.target === "content") {
    chrome.tabs.query({ active: true, currentWindow: true }, async (tabs) => {
      const tab = tabs[0];
      if (!tab?.id) return;

      if (msg.type === "INJECT_SUBTITLES") {
        // Use executeScript to directly inject subtitle logic
        await chrome.scripting.executeScript({
          target: { tabId: tab.id },
          func: injectSubtitlesDirectly,
          args: [msg.segments]
        });
      } else if (msg.type === "REMOVE_SUBTITLES") {
        await chrome.scripting.executeScript({
          target: { tabId: tab.id },
          func: removeSubtitlesDirectly
        });
      } else {
        // For dubbing messages, use normal sendMessage
        chrome.tabs.sendMessage(tab.id, msg);
      }
    });
    return true;
  }
});

// These functions are injected directly into the page context
function injectSubtitlesDirectly(segments) {
  // Remove existing
  const existing = document.getElementById('urdu-sub-overlay');
  if (existing) existing.remove();
  if (window._urduSyncInterval) clearInterval(window._urduSyncInterval);

  // Store segments globally
  window._urduSegments = segments;

  // Create subtitle element
  const el = document.createElement('div');
  el.id = 'urdu-sub-overlay';
  el.style.cssText = `
    position: fixed !important;
    bottom: 15% !important;
    left: 50% !important;
    transform: translateX(-50%) !important;
    z-index: 2147483647 !important;
    max-width: 70% !important;
    text-align: center !important;
    font-size: 22px !important;
    font-weight: bold !important;
    color: #ffffff !important;
    text-shadow: -2px -2px 0 #000, 2px -2px 0 #000, -2px 2px 0 #000, 2px 2px 0 #000 !important;
    line-height: 1.8 !important;
    direction: rtl !important;
    pointer-events: none !important;
    padding: 6px 16px !important;
    background: rgba(0,0,0,0.6) !important;
    border-radius: 8px !important;
    display: block !important;
    visibility: visible !important;
    opacity: 0;
    transition: opacity 0.15s ease;
  `;
  document.body.appendChild(el);

  // Sync with video
  window._urduSyncInterval = setInterval(() => {
    const video = document.querySelector('video');
    const sub = document.getElementById('urdu-sub-overlay');
    if (!video || !sub) return;
    const t = video.currentTime;
    const seg = window._urduSegments?.find(s => t >= s.start && t <= s.end);
    if (seg && seg.urdu) {
      sub.textContent = seg.urdu;
      sub.style.opacity = '1';
    } else {
      sub.style.opacity = '0';
    }
  }, 100);
}

function removeSubtitlesDirectly() {
  const el = document.getElementById('urdu-sub-overlay');
  if (el) el.remove();
  if (window._urduSyncInterval) {
    clearInterval(window._urduSyncInterval);
    window._urduSyncInterval = null;
  }
  window._urduSegments = null;
}
