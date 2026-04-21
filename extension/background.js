// Background service worker
// Opens side panel when extension icon is clicked

chrome.runtime.onInstalled.addListener(() => {
  chrome.sidePanel.setOptions({ path: "popup.html", enabled: true });
});

chrome.action.onClicked.addListener(async (tab) => {
  await chrome.sidePanel.open({ windowId: tab.windowId });
});
