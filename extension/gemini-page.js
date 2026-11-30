(() => {
  if (location.origin !== "https://gemini.google.com") return false;

  const visible = (element) => Boolean(element?.getClientRects().length);
  const find = (selectors, root = document) => {
    for (const selector of selectors) {
      const element = [...root.querySelectorAll(selector)].find(visible);
      if (element) return element;
    }
    return null;
  };

  function composer() {
    return find([
      'rich-textarea [contenteditable="true"]',
      '.ql-editor[contenteditable="true"]',
      '[contenteditable="true"][role="textbox"]',
      'textarea[aria-label*="prompt" i]',
    ]);
  }

  function stopButton() {
    return find(['button.stop-button', 'button[data-test-id="stop-button"]',
      'button[aria-label*="stop response" i]', 'button[aria-label*="stop generating" i]',
      'button[aria-label*="stop streaming" i]', 'button[aria-label*="停止生成"]',
      'button[aria-label*="停止回复"]', 'button[aria-label*="停止回答"]',
      'button[aria-label="停止"]', 'button[aria-label*="停止回覆"]']);
  }

  const SEND_SELECTORS = ['button.send-button', 'button[data-test-id="send-button"]',
    'button[aria-label="Send message" i]', 'button[aria-label="发送消息"]',
    'button[aria-label="发送"]', 'button[aria-label="傳送訊息"]'];
  function sendButton() { return find(SEND_SELECTORS); }
  function sendReady() {
    const button = sendButton();
    return Boolean(button) && !button.disabled && button.getAttribute("aria-disabled") !== "true";
  }

  async function attach(payload) {
    let image;
    try { image = JSON.parse(payload); } catch { return {ok: false, error: "附件参数无效。"}; }
    if (typeof image.b64 !== "string" || !image.b64) return {ok: false, error: "附件缺少图片数据。"};
    const input = composer();
    if (!input) return {ok: false, error: "没有找到 Gemini 输入框。"};
    if (stopButton()) return {ok: false, error: "Gemini 还在回复，无法附加图片。"};
    const bytes = Uint8Array.from(atob(image.b64), (char) => char.charCodeAt(0));
    const file = new File([bytes], image.name || "image.png", {type: image.mime || "image/png"});
    const thumbs = () => [...document.querySelectorAll("img")]
      .filter((i) => /blob:|data:/.test(i.src) && i.getBoundingClientRect().width > 24).length;
    const before = thumbs();
    const transfer = new DataTransfer();
    transfer.items.add(file);
    input.focus();
    input.dispatchEvent(new ClipboardEvent("paste", {clipboardData: transfer, bubbles: true, cancelable: true}));
    const deadline = Date.now() + 15_000;
    while (Date.now() < deadline) {
      if (thumbs() > before && sendReady()) return {ok: true, name: file.name};
      await new Promise((resolve) => setTimeout(resolve, 250));
    }
    return {ok: false, error: "图片未能附加到输入框（缩略图或发送按钮未就绪）。可能是页面拦截了合成粘贴或上传超时。"};
  }

  async function send(text) {
    const input = composer();
    if (!input) return {ok: false, error: "没有找到 Gemini 输入框，请先登录或打开聊天。"};
    if (stopButton()) return {ok: false, error: "Gemini 还在回复，请等这条回复完成。"};
    const existing = (input.value ?? input.innerText).trim();
    if (existing) return {ok: false, error: "Gemini 输入框里已有草稿。请检查草稿后手动发送。"};
    input.focus();
    if (!document.execCommand("insertText", false, text) ||
        !(input.value ?? input.innerText).includes(text.slice(-50))) {
      return {ok: false, error: "未能核对填入的文字。请检查 Gemini 输入框。"};
    }

    // The page enables Send asynchronously when its contenteditable updates.
    for (let attempt = 0; attempt < 12; attempt++) {
      if (sendReady() && !stopButton()) {
        sendButton().click();
        for (let check = 0; check < 30; check++) {
          await new Promise((resolve) => setTimeout(resolve, 100));
          if (!input.isConnected || !(input.value ?? input.innerText).trim() || stopButton()) {
            return {ok: true};
          }
        }
        return {ok: false, error: "网页未确认已提交，请检查 Gemini 草稿或消息，避免重复发送。"};
      }
      await new Promise((resolve) => setTimeout(resolve, 100));
    }
    return {ok: false, error: "已填入 Gemini 输入框，请在 Gemini 网页确认并点击发送。"};
  }

  function read(preferToolJson = true) {
    if (stopButton()) return {ok: true, waiting: "Gemini 还在生成，回复完成后会自动接收。"};
    const blocks = [...document.querySelectorAll('model-response')].filter(visible);
    const last = blocks.at(-1);
    const message = last
      ? find(['message-content', '.markdown', '.model-response-text'], last) || last
      : [...document.querySelectorAll('message-content.model-response-text')].filter(visible).at(-1);
    if (!message) return {ok: true, waiting: "目前还没有可读取的 Gemini 回复。"};
    if (last?.matches('[aria-busy="true"]') || message.closest('[aria-busy="true"]')) {
      return {ok: true, waiting: "Gemini 还在生成，回复完成后会自动接收。"};
    }
    const code = [...message.querySelectorAll('pre, code-block')]
      .map((block) => (block.matches("pre") ? block : block.querySelector("pre") || block).innerText.trim())
      .filter((text) => text.startsWith("{") && text.endsWith("}"));
    const text = preferToolJson && [...new Set(code)].length === 1 ? code[0] : message.innerText.trim();
    return text ? {ok: true, text} : {ok: true, waiting: "Gemini 回复暂时没有可读取的文字。"};
  }

  const conversation = () => location.pathname.match(/^\/(?:u\/\d+\/)?(?:app|chat)\/[^/]+/)?.[0] || null;
  function freshChat() {
    return /^\/(?:u\/\d+\/)?app\/?$/.test(location.pathname) && !conversation();
  }

  function loginRequired() {
    const selectors = [
      'a[href*="accounts.google.com/ServiceLogin"]', 'a[aria-label="Sign in" i]',
      'button[aria-label="Sign in" i]', 'a[aria-label="登录"]', 'button[aria-label="登录"]',
    ];
    return Boolean(find(selectors));
  }

  function pageIssue() {
    if (composer()) return "";
    const text = (document.body?.innerText || "").slice(0, 6_000);
    if (/在您?的?地区|不可用|not available in (your|this) (country|region)|支持的地|regions where/i.test(text)) return "region";
    if (/额度|用尽|已达上限|out of (quota|free)|try again later|稍后再试|temporarily (limited|restricted)/i.test(text)) return "quota";
    if (loginRequired()) return "login";
    const retry = find(['button[aria-label*="重试"]', 'button[aria-label*="再试"]', 'button[aria-label*="重新加载"]',
      'button[aria-label*="try again" i]', 'button[aria-label*="reload" i]']) ||
      [...document.querySelectorAll("button")].find((b) => visible(b) && /重试|再试一次|重新加载|try again|reload/i.test(b.innerText || ""));
    if (retry) return "load";
    return document.readyState !== "complete" ? "loading" : "unknown";
  }

  function sentQuestionMatches(question) {
    const prompts = [...document.querySelectorAll(
      "user-query, [data-test-id='user-query'], [data-test-id='user-query-content']",
    )].filter(visible);
    const last = prompts.at(-1);
    if (!last) return false;
    const fold = (text) => text?.replace(/\s+/g, " ").trim() || "";
    const expected = fold(question);
    const rendered = fold(last.innerText);
    const complete = fold(last.textContent);
    if (expected.length < 45) return rendered.includes(expected) || complete.includes(expected);
    return rendered.includes(expected.slice(0, 90)) || complete.includes(expected.slice(0, 90));
  }

  globalThis.agyGeminiPage = async (operation, value, expected) => {
    const norm = (path) => (path || "").replace(/^\/u\/\d+/, "").replace(/\/+$/, "");
    const current = conversation();
    if (expected && norm(current) !== norm(expected)) {
      return {ok: false, error: "Gemini 已切换对话，已停止接收本次回复。"};
    }
    if (operation === "advisor-attach") {
      return await attach(value);
    }
    if (operation === "advisor-ready" || operation === "advisor-send") {
      if (!expected && !freshChat()) {
        return {ok: false, error: "顾问标签页已进入其他对话，请重新发起顾问请求。"};
      }
      const waiting = loginRequired() || !composer();
      if (operation === "advisor-ready") return {ok: true, waiting: waiting ? (pageIssue() || "unknown") : false};
      if (waiting) return {ok: false, error: "Gemini 网页需要登录或输入框尚未就绪。"};
      return send(value);
    }
    if (operation === "advisor-read") {
      const matched = sentQuestionMatches(value);
      if (!matched && (expected || (!current && !freshChat()))) {
        return {ok: false, error: "Gemini 对话已变化，已停止接收本次回复。"};
      }
      const result = matched ? read(false) : {ok: true, waiting: true};
      return {...result, matched, conversation: current || conversation()};
    }
    const result = operation === "send" ? await send(value) : read();
    return {...result, conversation: current || conversation()};
  };
  return true;
})()

