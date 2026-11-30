/* Agy Mini M1 探针：验证扩展能否程序化向 gemini.google.com 注入图片。
 * 用法：在已登录的 Gemini 对话页打开 DevTools Console，整段粘贴运行。
 * 观察两件事：① [agy-probe] 输出行；② 页面输入框是否出现缩略图。
 * 出现缩略图 = 该注入路线可行；随后可手动点发送，验证上传完成信号。 */
(async () => {
  const out = (k, v) => console.log(`[agy-probe] ${k}:`, typeof v === "object" ? JSON.stringify(v) : v);

  const canvas = document.createElement("canvas");
  canvas.width = 640; canvas.height = 240;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, 640, 240);
  ctx.fillStyle = "#c33"; ctx.fillRect(20, 20, 120, 90);
  ctx.fillStyle = "#3a6"; ctx.fillRect(170, 70, 120, 90);
  ctx.fillStyle = "#69c"; ctx.fillRect(320, 20, 120, 90);
  ctx.fillStyle = "#111"; ctx.font = "bold 34px monospace";
  ctx.fillText("AGY-PROBE-314", 20, 150);
  ctx.fillStyle = "#555"; ctx.font = "16px monospace";
  ctx.fillText("synthetic injection probe, not a screenshot", 20, 200);
  const blob = await new Promise((r) => canvas.toBlob(r, "image/png"));
  const file = new File([blob], "agy-probe.png", { type: "image/png" });
  out("test image bytes", blob.size);

  const inputs = [...document.querySelectorAll('input[type="file"]')];
  out("input[type=file] count", inputs.length);
  out("accept attrs", inputs.map((i) => i.accept || "(none)"));

  const composer = document.querySelector('rich-textarea [contenteditable="true"]') ||
    document.querySelector('.ql-editor[contenteditable="true"]') ||
    document.querySelector('[contenteditable="true"][role="textbox"]');
  out("composer found", Boolean(composer));

  const waitThumbnail = (ms) => new Promise((resolve) => {
    const deadline = Date.now() + ms;
    const tick = () => {
      const img = [...document.querySelectorAll("img")].find((i) => /blob:|data:/.test(i.src) && i.getBoundingClientRect().width > 24);
      if (img) return resolve({ thumbnail: true, src: img.src.slice(0, 40) });
      if (Date.now() > deadline) return resolve({ thumbnail: false });
      setTimeout(tick, 250);
    };
    tick();
  });

  if (inputs.length) {
    try {
      const dt = new DataTransfer();
      dt.items.add(file);
      Object.defineProperty(inputs[0], "files", { value: dt.files, configurable: true });
      inputs[0].dispatchEvent(new Event("change", { bubbles: true }));
      out("A: input.files+change", "dispatched, waiting for thumbnail…");
      out("A result", await waitThumbnail(4000));
      return;
    } catch (error) {
      out("A: blocked", error.message);
    }
  }
  if (composer) {
    const dt = new DataTransfer();
    dt.items.add(file);
    const ev = new ClipboardEvent("paste", { clipboardData: dt, bubbles: true, cancelable: true });
    composer.focus();
    composer.dispatchEvent(ev);
    out("B: synthetic paste", `dispatched (isTrusted=${ev.isTrusted}), waiting for thumbnail…`);
    out("B result", await waitThumbnail(4000));
    return;
  }
  out("result", "no viable injection target found on this page state");
})();
