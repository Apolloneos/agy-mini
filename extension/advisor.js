const BASE = "http://127.0.0.1:8766/advisor";
const GEMINI = "https://gemini.google.com/";
const WAIT_MS = 170_000;
const READY_MS = 65_000;
const STABLE_MS = 2_600;
const byId = (id) => document.getElementById(id);
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const normPath = (url) => {
  try { return new URL(url).pathname.replace(/^\/u\/\d+/, "").replace(/\/+$/, ""); }
  catch { return ""; }
};
let tabId = null;
let cancelled = false;
let completed = false;

function show(text, error = false) {
  const status = byId("advisor-status");
  status.textContent = text;
  status.classList.toggle("alert", error);
}

async function broker(path, key, body = {}) {
  const response = await fetch(BASE + path, {
    method: "POST",
    headers: {"Content-Type": "application/json", "X-Agy-Advisor": key},
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(5_000),
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || "本地顾问通道暂时不可用。");
  return payload;
}

async function checkTab() {
  let tab;
  try {
    tab = await chrome.tabs.get(tabId);
  } catch {
    throw new Error("本次顾问的 Gemini 标签页已关闭。请重新发起请求。");
  }
  if (cancelled) throw new Error("已取消顾问等待。");
  return tab;
}

async function webpage(operation, text = "", conversation = null) {
  const tab = await checkTab();
  if (!tab.url?.startsWith(GEMINI)) {
    if (operation === "advisor-ready") return {waiting: true};
    throw new Error("Gemini 标签页已离开当前对话，已停止接收本次回复。");
  }
  if (tab.status === "loading" && operation !== "advisor-send") return {waiting: true};
  try {
    await chrome.scripting.executeScript({target: {tabId}, files: ["gemini-page.js"]});
    const [reply] = await chrome.scripting.executeScript({
      target: {tabId},
      func: (kind, question, expected) => globalThis.agyGeminiPage(kind, question, expected),
      args: [operation, text, conversation],
    });
    if (!reply?.result?.ok) throw new Error(reply?.result?.error || "无法读取 Gemini 网页。");
    return reply.result;
  } catch (error) {
    if (operation !== "advisor-send" && operation !== "advisor-attach" &&
        /frame|access|navigat/i.test(error.message)) {
      return {waiting: "net"}; // 页面未就绪或正被浏览器错误页占用
    }
    throw error;
  }
}

function describeReady(chatPath, tally, reloads) {
  const top = Object.entries(tally).sort((a, b) => b[1] - a[1])[0]?.[0] || "unknown";
  const resume = chatPath ? "未能恢复到指定对话（可能已删除或属于其他账号）。" : "";
  const messages = {
    login: resume + "Gemini 尚未登录或登录已失效。请在打开的标签页完成登录后重试。",
    region: resume + "当前网络或所在地区无法使用 Gemini 网页版。请调整代理/网络环境后重试。",
    quota: resume + "Gemini 页面出现额度或限流提示。请到该标签页查看说明后再试。",
    load: resume + "Gemini 页面加载失败（已自动刷新 " + reloads + " 次）。请检查网络后重试。",
    net: resume + "无法访问 Gemini 页面（连接或标签页异常，已自动刷新 " + reloads + " 次）。请检查网络后重试。",
    loading: resume + "Gemini 页面长时间未完成加载。请检查网络，或手动刷新该标签页后重试。",
  };
  return messages[top] || (resume + "Gemini 输入框未就绪。请在打开的标签页查看页面状态（登录、验证、弹窗或新版界面提示）。");
}

async function geminiStart(requestedAccount) {
  if (typeof requestedAccount === "string" && /^\d{1,3}$/.test(requestedAccount)) {
    return GEMINI + "u/" + requestedAccount + "/app";
  }
  const tabs = await chrome.tabs.query({url: GEMINI + "*"});
  tabs.sort((a, b) => (b.lastAccessed || 0) - (a.lastAccessed || 0));
  for (const tab of tabs) {
    const account = new URL(tab.url).pathname.match(/^\/u\/(\d+)\/(?:app|chat)(?:\/|$)/)?.[1];
    if (account) return GEMINI + "u/" + account + "/app";
  }
  return GEMINI + "app";
}

async function ensureActive(key) {
  try {
    await broker("/active", key);
  } catch {
    throw new Error("Claude Code 的本次顾问请求已结束或断开。");
  }
}

async function consult(question, requestedAccount, key, chatPath, images = []) {
  let target;
  if (chatPath) {
    if (!/^\/(?:u\/\d+\/)?(?:app|chat)\/[\w.\-]{1,120}$/.test(chatPath.replace(/\/+$/, ""))) {
      throw new Error("续接的对话路径格式无效，请改为新开一次咨询。");
    }
    target = GEMINI + chatPath.replace(/^\//, "").replace(/\/+$/, "");
  } else {
    target = await geminiStart(requestedAccount);
  }
  const wanted = normPath(target);
  let reused = null;
  if (chatPath) {
    const tabs = await chrome.tabs.query({url: GEMINI + "*"});
    reused = tabs.find((tab) => normPath(tab.url) === wanted) || null;
  }
  if (reused) {
    tabId = reused.id;
    await chrome.tabs.update(reused.id, {active: true});
  } else {
    const conversationTab = await chrome.tabs.create({url: target, active: true});
    tabId = conversationTab.id;
  }
  byId("advisor-focus").disabled = false;
  byId("advisor-cancel").disabled = false;
  show(chatPath ? "正在回到上一次的 Gemini 对话。如果网页要求登录，请正常登录。"
    : "正在打开一个新的 Gemini 对话。如果网页要求登录，请正常登录。");
  let conversation = chatPath ? wanted : null;
  let readyUntil = Date.now() + READY_MS;
  const tally = {};
  let reloads = 0;
  while (Date.now() < readyUntil) {
    const probe = await webpage("advisor-ready", "", conversation);
    if (!probe.waiting) break;
    const issue = typeof probe.waiting === "string" ? probe.waiting : "unknown";
    tally[issue] = (tally[issue] || 0) + 1;
    const broken = (tally.load || 0) + (tally.unknown || 0) + (tally.loading || 0);
    if (reloads < 2 && (issue === "net" || (broken >= 12 && (issue === "load" || issue === "unknown" || issue === "loading")))) {
      reloads++;
      readyUntil += 20_000; // 每次刷新给页面留 20 秒恢复窗口
      show("检测到 Gemini 页面未能正常加载，正在进行第 " + reloads + " 次自动刷新。");
      await chrome.tabs.reload(tabId).catch(() => {});
      await sleep(5_000);
    }
    await sleep(600);
  }
  if (Date.now() >= readyUntil) throw new Error(describeReady(chatPath, tally, reloads));

  await ensureActive(key);
  for (let index = 0; index < images.length; index++) {
    const image = images[index];
    show(`正在附加第 ${index + 1}/${images.length} 张图片：${image.name}…`);
    await webpage("advisor-attach", JSON.stringify(image), conversation);
    await sleep(400); // 让页面完成上传状态迁移再叠下一张
  }
  await webpage("advisor-send", question, conversation);
  show("顾问问题已发送，正在等待 Gemini 网页生成回复。");

  let stable = "";
  let since = 0;
  const deadline = Date.now() + WAIT_MS;
  let nextCheck = Date.now() + 5_000;
  while (Date.now() < deadline) {
    if (Date.now() >= nextCheck) {
      await ensureActive(key);
      nextCheck = Date.now() + 5_000;
    }
    const reply = await webpage("advisor-read", question, conversation);
    if (reply.matched && reply.conversation) conversation = reply.conversation;
    if (reply.waiting || !reply.matched || !reply.text) {
      stable = "";
    } else if (reply.text !== stable) {
      stable = reply.text;
      since = Date.now();
    } else if (Date.now() - since >= STABLE_MS) {
      if (stable.length > 24_000) throw new Error("Gemini 网页回复太长。请缩小问题后再试。");
      return stable;
    }
    await sleep(900);
  }
  throw new Error("没有等到本次顾问问题的完整回复。请查看 Gemini 对话中的登录、生成或额度状态。");
}

byId("advisor-focus").addEventListener("click", () => {
  if (tabId) void chrome.tabs.update(tabId, {active: true}).catch(() => {
    show("本次顾问的 Gemini 标签页已关闭。", true);
  });
});
byId("advisor-cancel").addEventListener("click", () => { if (!completed) cancelled = true; });

async function run() {
  const key = location.hash.slice(1);
  history.replaceState(null, "", location.pathname);
  if (!/^[\w-]{43}$/.test(key)) {
    show("没有检测到当前顾问请求。请从 Claude Code 发起。", true);
    return;
  }
  let finishKey;
  try {
    const job = await broker("/claim", key);
    finishKey = job.finishKey;
    byId("advisor-question").textContent = job.question;
    byId("advisor-prompt").hidden = false;
    const reply = await consult(job.question, job.account, finishKey, job.chatPath || null, job.images || []);
    if (cancelled) throw new Error("已取消顾问等待。");
    let chat = "";
    try {
      const done = await chrome.tabs.get(tabId);
      chat = (new URL(done.url).pathname.match(/^\/(?:u\/\d+\/)?(?:app|chat)\/[\w.\-]{1,120}/) || [""])[0];
    } catch {
      // 标签页信息不可得时按无续接句柄交付，不影响本次建议本身。
    }
    await broker("/finish", finishKey, chat ? {reply, chat} : {reply});
    show(chat ? "Gemini 的建议已交回 Claude Code。同任务可带该对话继续追问。"
      : "Gemini 的建议已交回 Claude Code。");
  } catch (error) {
    const message = String(error.message || error).slice(0, 1_000);
    if (finishKey) await broker("/finish", finishKey, {error: message}).catch(() => {});
    show(message, true);
  } finally {
    completed = true;
    byId("advisor-cancel").disabled = true;
  }
}

void run();

