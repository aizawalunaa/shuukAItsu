"use strict";
// Markdown của bản tóm tắt AI thành DOM. Chỉ những gì prompt cho phép: tiêu đề, danh sách, đậm,
// nghiêng, code, bảng. Link chỉ hiện chữ, không bấm được. Không dùng innerHTML.

const INLINE = /\\([!-/:-@[-`{-~])|\*\*(.+?)\*\*|`([^`]+)`|\*([^*\s][^*]*?)\*|\[([^\]]+)\]\([^)]*\)/;

function inline(text) {
  const nodes = [];
  let rest = text;
  for (let match = INLINE.exec(rest); match; match = INLINE.exec(rest)) {
    const [whole, escaped, bold, code, italic, link] = match;
    if (match.index) nodes.push(rest.slice(0, match.index));
    if (escaped) nodes.push(escaped);
    else if (bold) nodes.push(h("strong", {}, inline(bold)));
    else if (code) nodes.push(h("code", {}, code));
    else if (italic) nodes.push(h("em", {}, inline(italic)));
    else nodes.push(...inline(link));
    rest = rest.slice(match.index + whole.length);
  }
  if (rest) nodes.push(rest);
  return nodes;
}

function table(lines) {
  const cells = (line) => line.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
  const [head, , ...body] = lines;
  return h("table", {},
    h("thead", {}, h("tr", {}, cells(head).map((c) => h("th", { scope: "col" }, inline(c))))),
    h("tbody", {}, body.map((line) => h("tr", {}, cells(line).map((c) => h("td", {}, inline(c)))))));
}

function markdown(text) {
  const blocks = [];
  const lists = []; // danh sách đang mở, theo độ thụt vào
  const lines = text.split("\n");
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const item = /^(\s*)([-*+・]|\d+[.)])\s+(.*)$/.exec(line);
    if (item) {
      const depth = item[1].length;
      while (lists.length && lists.at(-1).depth > depth) lists.pop();
      if (!lists.length || lists.at(-1).depth < depth) {
        const list = h(/\d/.test(item[2]) ? "ol" : "ul", {});
        if (lists.length) lists.at(-1).node.lastElementChild.append(list);
        else blocks.push(list);
        lists.push({ depth, node: list });
      }
      lists.at(-1).node.append(h("li", {}, inline(item[3])));
      continue;
    }
    if (!line.trim()) continue; // dòng trống giữa các mục không cắt danh sách
    if (lists.length && /^\s{2,}/.test(line)) {
      lists.at(-1).node.lastElementChild.append(" ", ...inline(line.trim()));
      continue;
    }
    lists.length = 0;
    const heading = /^#{1,6}\s+(.*?)\s*#*$/.exec(line);
    if (heading) {
      blocks.push(h("h3", {}, inline(heading[1])));
    } else if (/^\s*\|/.test(line) && /^\s*\|?[\s:|-]+$/.test(lines[i + 1] || "")) {
      const rows = [];
      while (/^\s*\|/.test(lines[i] || "")) rows.push(lines[i++]);
      i--;
      blocks.push(h("div", { class: "scroll-x", tabindex: "0" }, table(rows)));
    } else if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) {
      blocks.push(h("hr", {}));
    } else {
      const last = blocks.at(-1);
      if (last?.tagName === "P" && lines[i - 1]?.trim()) last.append(h("br", {}), ...inline(line.trim()));
      else blocks.push(h("p", {}, inline(line.trim())));
    }
  }
  return foldEmpty(blocks);
}

// AI ghi "Không có" cho mục trống, theo ngôn ngữ của bản tóm tắt. Gộp lại thành một dòng nhạt để mắt lướt qua được.
const NOTHING = /^\s*(không có( thông tin)?|none|nothing|なし|特になし|ありません)[.。\s]*$/i;
function foldEmpty(blocks) {
  const kept = [];
  for (let i = 0; i < blocks.length; i++) {
    const [head, body, after] = [blocks[i], blocks[i + 1], blocks[i + 2]];
    const alone = !after || after.tagName === "H3";
    if (head.tagName === "H3" && body && alone && NOTHING.test(body.textContent)) {
      kept.push(h("p", { class: "none" }, t("{name}: không có", { name: head.textContent })));
      i++;
    } else {
      kept.push(head);
    }
  }
  return kept;
}
