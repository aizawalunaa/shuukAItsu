"use strict";
// Dựng DOM. Mọi chữ đi qua createTextNode, nên chữ từ mypage hay từ AI không bao giờ thành HTML.

const GLYPHS = {
  add: 0xe710, back: 0xe72b, calendar: 0xe787, check: 0xe73e,
  close: 0xe711, copy: 0xe8c8, dashboard: 0xf246, delete: 0xe74d, down: 0xe70d, edit: 0xe70f, external: 0xe8a7, find: 0xe721, folder: 0xe8b7,
  forward: 0xe72a, form: 0xe77b, hide: 0xed1a, history: 0xe81c, home: 0xe80f, import: 0xe8b5,
  inbox: 0xe715, key: 0xe8d7, list: 0xe8fd, lock: 0xe72e, max: 0xe740, min: 0xe73f, more: 0xe712, newFolder: 0xe8f4, notes: 0xe70b, panel: 0xe90d, person: 0xe77b,
  refresh: 0xe72c, save: 0xe896, send: 0xe724, settings: 0xe713, side: 0xe700, star: 0xe735, stop: 0xe71a, tag: 0xe8ec,
  undo: 0xe7a7, warning: 0xe7ba,
};

function h(tag, props, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else node.setAttribute(name, value === true ? "" : value);
  }
  node.append(...children.flat(3).filter((c) => c !== null && c !== undefined && c !== false && c !== ""));
  return node;
}

function glyph(name) {
  return h("span", { class: "glyph", "aria-hidden": "true" }, String.fromCharCode(GLYPHS[name]));
}

// key: để trả lại focus sau khi vẽ lại
function button(label, act, { icon, main, key, title, disabled } = {}) {
  return h("button", {
    type: "button", class: main ? "btn btn-main" : "btn", "data-key": key, title, disabled,
    onclick: act,
  }, icon && glyph(icon), h("span", {}, label));
}

function iconButton(icon, label, act, { key, pressed, disabled } = {}) {
  return h("button", {
    type: "button", class: "icon", "aria-label": label, title: label, "data-key": key, disabled,
    "aria-pressed": pressed === undefined ? undefined : String(pressed), onclick: act,
  }, glyph(icon));
}

// Ctrl+S trong một form
function onSaveKey(save) {
  return (e) => {
    if (!e.ctrlKey || e.key.toLowerCase() !== "s") return;
    e.preventDefault();
    save();
  };
}

// Đang gõ dở tiếng Nhật, tiếng Việt (IME) mà thay ô nhập thì mất chữ. Đợi gõ xong mới vẽ lại.
const typing = { on: false, missed: false };
addEventListener("compositionstart", () => { typing.on = true; });
addEventListener("compositionend", () => {
  typing.on = false;
  if (typing.missed) setTimeout(repaint);
  typing.missed = false;
});

// Đổi danh sách cũ thành danh sách mới mà không đụng vào dòng giữ nguyên: gỡ một dòng ra rồi gắn lại
// là hiệu ứng của nó chạy lại từ đầu
function patch(list, nodes) {
  const active = document.activeElement;
  const key = list.contains(active) ? active.dataset.key : "";
  const keep = new Set(nodes);
  for (const node of [...list.children]) if (!keep.has(node)) node.remove();
  nodes.forEach((node, i) => { if (list.children[i] !== node) list.insertBefore(node, list.children[i] || null); });
  if (key && !active.isConnected) list.querySelector(`[data-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
}

// Đọc hay đặt scrollTop bắt trình duyệt dàn trang ngay, nên chỉ hỏi hai vùng có cuộn, và không hỏi
// vùng giữa lúc đổi màn hình (shown trống): nó vừa về đầu trang rồi
const SCROLLING = ".main, .companies";

// Thay nội dung một vùng, giữ nguyên focus, con trỏ và chỗ đang cuộn
function paint(region, ...nodes) {
  const active = document.activeElement;
  const inside = region.contains(active) && active !== region;
  if (inside && typing.on) { typing.missed = true; return; }
  const caret = inside && /^(INPUT|TEXTAREA)$/.test(active.tagName) ? [active.selectionStart, active.selectionEnd] : [null];
  const key = inside ? active.dataset.key : "";
  const top = region.matches(SCROLLING) && (region !== main || shown) && region.scrollTop;
  region.replaceChildren(...nodes.flat(3).filter(Boolean));
  if (top) region.scrollTop = top;
  if (!inside) return;
  const same = key && region.querySelector(`[data-key="${CSS.escape(key)}"]`);
  if (same) {
    same.focus({ preventScroll: true });
    if (caret[0] !== null) same.setSelectionRange(...caret);
  }
  else if (region.tabIndex === -1 && region.hasAttribute("tabindex")) region.focus({ preventScroll: true });
}

// Các dòng vừa xuất hiện thì hiện lần lượt. Dòng đã có thì đứng yên.
const MAX_STEPS = 6;
function stagger(nodes, known) {
  let step = 0;
  for (const node of nodes) {
    const id = node.dataset.item;
    if (known && !known.has(id)) {
      node.classList.add("arrive");
      node.style.setProperty("--i", Math.min(step++, MAX_STEPS));
    }
  }
  return new Set(nodes.map((node) => node.dataset.item));
}

function hasJapanese(text) {
  return /[\u3040-\u30ff\u4e00-\u9fff]/.test(text);
}

// Tên công ty và nguyên văn tiếng Nhật: báo ngôn ngữ để chữ Hán hiện đúng kiểu Nhật
function lang(text) {
  return hasJapanese(text) ? "ja" : undefined;
}
