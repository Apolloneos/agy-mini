// Render the conversation without inserting model-supplied HTML.
function markdown(text) {
  const root = document.createElement("div");
  root.className = "markdown";

  function inline(parent, value) {
    const pattern = /(\x60[^\x60\n]+\x60|\*\*[^*\n]+\*\*|__[^_\n]+__|\*[^*\n]+\*|\[[^\]\n]+\]\(https?:\/\/[^\s)]+\))/gi;
    let offset = 0;
    for (const match of value.matchAll(pattern)) {
      parent.append(document.createTextNode(value.slice(offset, match.index)));
      const token = match[0];
      let node;
      if (token.startsWith("[")) {
        const separator = token.lastIndexOf("](");
        node = document.createElement("a");
        node.href = token.slice(separator + 2, -1);
        node.target = "_blank";
        node.rel = "noopener noreferrer";
        node.textContent = token.slice(1, separator);
      } else {
        const bold = token.startsWith("**") || token.startsWith("__");
        const trim = bold ? 2 : 1;
        node = document.createElement(token[0] === "\x60" ? "code" : bold ? "strong" : "em");
        node.textContent = token.slice(trim, -trim);
      }
      parent.append(node);
      offset = match.index + token.length;
    }
    parent.append(document.createTextNode(value.slice(offset)));
  }

  const lines = text.replace(/\r\n?/g, "\n").split("\n");
  const listItem = /^\s*(?:([-*+])|(\d+)[.)])\s+(.+)/;
  const cells = (line) => line.trim().replace(/^\||\|$/g, "").split(/(?<!\\)\|/).map(x => x.trim().replace(/\\\|/g, "|"));
  const separator = (line) => /^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(line || "");
  let paragraph = [];
  const flush = () => {
    if (!paragraph.length) return;
    const p = document.createElement("p");
    paragraph.forEach((line, index) => {
      if (index) p.append(document.createElement("br"));
      inline(p, line);
    });
    root.append(p);
    paragraph = [];
  };

  for (let index = 0; index < lines.length; index++) {
    const line = lines[index];
    const fence = line.match(/^\s{0,3}(\x60{3,}|~{3,})\s*[\w+-]*\s*$/);
    const heading = line.match(/^\s{0,3}(#{1,6})\s+(.+)$/);
    const bullet = line.match(listItem);
    if (!line.trim()) {
      flush();
    } else if (fence) {
      flush();
      const content = [];
      const close = new RegExp("^\\s{0,3}" + fence[1][0] + "{" + fence[1].length + ",}\\s*$");
      while (++index < lines.length && !close.test(lines[index])) content.push(lines[index]);
      const pre = document.createElement("pre");
      const code = document.createElement("code");
      code.textContent = content.join("\n");
      pre.append(code);
      root.append(pre);
    } else if (heading) {
      flush();
      const element = document.createElement("h" + Math.min(6, heading[1].length + 2));
      inline(element, heading[2]);
      root.append(element);
    } else if (line.includes("|") && separator(lines[index + 1])) {
      flush();
      const table = document.createElement("table");
      const addRow = (section, values, type) => {
        const tr = section.insertRow();
        for (const value of values) {
          const cell = document.createElement(type);
          inline(cell, value);
          tr.append(cell);
        }
      };
      addRow(table.createTHead(), cells(line), "th");
      const tbody = table.createTBody();
      index++;
      while (lines[index + 1]?.includes("|")) addRow(tbody, cells(lines[++index]), "td");
      const scroller = document.createElement("div");
      scroller.className = "table-scroll";
      scroller.append(table);
      root.append(scroller);
    } else if (bullet) {
      flush();
      const ordered = Boolean(bullet[2]);
      const list = document.createElement(ordered ? "ol" : "ul");
      if (ordered) list.start = Number(bullet[2]);
      let item = bullet;
      while (item && Boolean(item[2]) === ordered) {
        const li = document.createElement("li");
        inline(li, item[3]);
        list.append(li);
        item = (lines[++index] || "").match(listItem);
      }
      index--;
      root.append(list);
    } else if (/^\s*>/.test(line)) {
      flush();
      const quote = document.createElement("blockquote");
      inline(quote, line.replace(/^\s*>\s?/, ""));
      root.append(quote);
    } else if (/^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/.test(line)) {
      flush();
      root.append(document.createElement("hr"));
    } else {
      paragraph.push(line);
    }
  }
  flush();
  return root;
}
