chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch(console.error);

chrome.runtime.onMessage.addListener((message, sender) => {
  if (message?.type !== "agy-open-advisor" || sender.frameId !== 0 ||
      sender.url?.split("#")[0] !== "http://127.0.0.1:8766/advisor/open" ||
      !sender.tab?.id || typeof message.key !== "string" || !/^[\w-]{43}$/.test(message.key)) return;
  const target = chrome.runtime.getURL("advisor.html") + "#" + message.key;
  void chrome.tabs.update(sender.tab.id, {url: target}).catch(console.error);
});

