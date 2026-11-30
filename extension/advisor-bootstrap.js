(() => {
  if (location.origin !== "http://127.0.0.1:8766" || location.pathname !== "/advisor/open") return;
  const key = location.hash.slice(1);
  if (!/^[\w-]{43}$/.test(key)) return;
  history.replaceState(null, "", location.pathname);
  void chrome.runtime.sendMessage({type: "agy-open-advisor", key});
})();

