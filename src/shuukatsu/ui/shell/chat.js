"use strict";
// Ngăn AI bên phải: phiên chat, danh sách phiên, kéo rộng hẹp, phóng to. Có ở trang chi tiết công ty,
// ở mypage, và ở Dashboard (hỏi về mọi công ty).

const chatBox = document.getElementById("chat");
const chatBody = document.getElementById("chat-body");
const grip = document.getElementById("grip");
const chatToggle = document.getElementById("chat-toggle");
const CHAT_PAGES = ["company", "web", "dashboard"];
const LEAST = 280;
const MOST = 720;
const WIDE = 620; // từ bề rộng này thì danh sách phiên nằm cạnh khung chat, không che nó

const panel = {
  max: false, // phủ hết phần bên phải cột công ty
  list: false, // đang xem danh sách phiên
  filter: "",
  renaming: 0,
  withPages: false,
  acting: false, // câu gõ vào là lệnh cho AI làm trên trang, không phải câu hỏi
  draft: "", // câu đang gõ dở, còn nguyên khi xem danh sách phiên hay đổi trang
  shown: { place: "", count: 0 }, // tin nhắn đã hiện, để chỉ tin mới mới có hiệu ứng
};

function canChat() {
  return CHAT_PAGES.includes(store.page.name) && store.list.rows.length > 0;
}
function chatShown() {
  return canChat() && store.panel.open;
}

function placeChat() {
  const on = chatShown();
  if (!on) panel.max = false;
  chatBox.hidden = !on;
  shell.toggleAttribute("data-chat-max", on && panel.max);
  shell.style.setProperty("--chat", `${store.panel.width}px`);
  chatToggle.hidden = !canChat();
  chatToggle.setAttribute("aria-pressed", String(on));
  const label = on ? t("Đóng ngăn AI") : t("Mở ngăn AI");
  chatToggle.ariaLabel = label;
  chatToggle.title = `${label} (Ctrl+J)`;
  grip.setAttribute("aria-valuenow", store.panel.width);
  grip.ariaLabel = t("Kéo để đổi bề rộng ngăn AI");
}

function maximize() {
  panel.max = !panel.max;
  placeChat();
  renderChat();
  reportSlot();
}

function renderChat() {
  placeChat();
  if (!chatShown()) return;
  const { chat } = store;
  const wide = chatBox.clientWidth >= WIDE;
  const place = `${chat.account}-${chat.id}`;
  const moved = panel.shown.place !== place;
  const old = moved ? chat.messages.length : panel.shown.count;
  panel.shown = { place, count: chat.messages.length };
  chatBox.toggleAttribute("data-wide", wide);
  const sessions = (wide || panel.list) && sessionList(chat);
  const reading = document.getElementById("talk")?.scrollTop;
  const asked = chat.permit?.id;
  const changed = moved || panel.asked !== asked || old !== chat.messages.length || panel.busy !== chat.busy;
  panel.busy = chat.busy;
  panel.asked = asked;
  paint(chatBody, chatHead(chat, wide), sessions, (wide || !panel.list) && talkBox(chat, old));
  fitAsk();
  const talk = document.getElementById("talk");
  if (!talk) return;
  if (changed) settleTalk(talk, chat);
  else if (reading) talk.scrollTop = reading;
}

function chatHead(chat, wide) {
  const now = chat.sessions.find((s) => s.id === chat.id);
  const title = panel.list && !wide ? t("Các phiên chat") : now?.title || t("Phiên mới");
  return h("div", { class: "chat-head" },
    !wide && (panel.list
      ? iconButton("back", t("Về phiên đang mở"), () => showList(false), { key: "chat-back" })
      : iconButton("history", t("Các phiên chat"), () => showList(true), { key: "chat-list" })),
    h("h2", { class: "clip", title, lang: lang(title) }, title),
    h("div", { class: "acts acts-tight" },
      iconButton("add", t("Phiên mới"), newChat, { key: "chat-new" }),
      iconButton(panel.max ? "min" : "max", panel.max ? t("Thu lại như cũ") : t("Phóng to ngăn AI"), maximize, { key: "chat-max" }),
      iconButton("close", t("Đóng ngăn AI"), () => call("chat", false), { key: "chat-close" })));
}

function newChat() {
  panel.list = false;
  call("newChat");
  renderChat();
  document.getElementById("ask")?.focus();
}

// --- danh sách phiên ---
function showList(on) {
  panel.list = on;
  panel.renaming = 0;
  renderChat();
  document.getElementById(on ? "chat-find" : "ask")?.focus();
}

function sessionList(chat) {
  const box = h("input", {
    id: "chat-find", type: "search", class: "field", "data-key": "chat-find", value: panel.filter, autocomplete: "off", spellcheck: "false",
    placeholder: t("Tìm phiên chat"), "aria-label": t("Tìm phiên chat"),
    oninput: (e) => { panel.filter = e.target.value; paint(document.getElementById("chat-sessions"), sessionRows(store.chat)); },
  });
  return h("section", { class: "sessions", "aria-label": t("Các phiên chat") },
    chat.sessions.length > 4 && box,
    h("ul", { id: "chat-sessions" }, sessionRows(chat)));
}

function sessionRows(chat) {
  const words = panel.filter.trim().toLocaleLowerCase();
  const list = chat.sessions.filter((s) => s.title.toLocaleLowerCase().includes(words));
  if (list.length) return list.map((s) => sessionRow(s, chat));
  return h("li", { class: "quiet" }, chat.sessions.length ? t("Không có phiên nào khớp.") : t("Chưa có phiên nào. Câu hỏi đầu tiên sẽ tạo một phiên."));
}

function sessionRow(session, chat) {
  if (panel.renaming === session.id) return h("li", { class: "session" }, renameBox(session));
  const open = () => { panel.list = false; call("openChat", session.id); renderChat(); };
  return h("li", { class: "session" },
    h("button", {
      type: "button", class: "session-open", "data-key": `chat-${session.id}`, "aria-current": session.id === chat.id ? "true" : undefined,
      title: session.title, onclick: open, ondblclick: () => rename(session.id),
      onkeydown: (e) => { if (e.key === "F2") rename(session.id); if (e.key === "Delete") call("deleteChat", session.id); },
    }, h("span", { class: "clip", lang: lang(session.title) }, session.title),
    h("span", { class: "session-when num" }, session.busy ? t("AI đang trả lời") : session.when)),
    h("div", { class: "acts acts-tight" },
      iconButton("edit", t("Đổi tên phiên"), () => rename(session.id), { key: `chat-name-${session.id}` }),
      iconButton("delete", t("Xóa phiên"), () => call("deleteChat", session.id), { key: `chat-delete-${session.id}` })));
}

function rename(id) {
  panel.renaming = id;
  renderChat();
  const box = document.getElementById("chat-name");
  box?.focus();
  box?.select();
}

function renameBox(session) {
  let done = false;
  const finish = (save) => (e) => {
    if (done) return;
    done = true;
    panel.renaming = 0;
    if (save && e.target.value.trim() && e.target.value !== session.title) call("renameChat", session.id, e.target.value);
    renderChat();
    if (e.type === "keydown") document.querySelector(`[data-key="chat-${session.id}"]`)?.focus();
  };
  return h("input", {
    id: "chat-name", class: "field", maxlength: "60", value: session.title, "aria-label": t("Tên phiên"), "data-key": "chat-name",
    onblur: finish(true),
    onkeydown: (e) => { if (e.key === "Enter" && !e.isComposing) finish(true)(e); if (e.key === "Escape") finish(false)(e); },
  });
}

// --- khung chat ---
function talkBox(chat, old) {
  const empty = !chat.messages.length && !chat.busy;
  const acting = chat.canAct && panel.acting;
  const ask = h("textarea", {
    id: "ask", rows: "2", "data-key": "ask", "aria-label": t("Câu hỏi cho AI"),
    placeholder: acting ? t("Bảo AI làm gì trên mypage") : chat.onPage ? t("Hỏi về trang đang mở") : chat.everyone ? t("Hỏi về mọi công ty") : t("Hỏi về công ty này"),
    oninput: (e) => { panel.draft = e.target.value; fitAsk(); },
    onkeydown: (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); sendQuestion(); } },
  });
  ask.value = panel.draft;
  const summarize = !acting && chat.onPage && button(t("Tóm tắt trang này"), () => call("summarize", panel.withPages), { main: true, key: "summarize", disabled: !chat.ready });
  const ideas = !acting && empty && chat.suggestions.map((s) => button(s.label, () => call("ask", s.text, panel.withPages), { key: `ask-${s.label}`, disabled: !chat.ready }));
  return h("section", { class: "talk-box", "aria-label": t("Phiên đang mở") },
    h("div", { class: "talk", id: "talk", tabindex: "-1" },
      chat.messages.map((m, i) => bubble(m, i >= old)),
      chat.hint && h("p", { class: "quiet", role: "status" }, chat.hint),
      chat.permit && permitBox(chat.permit),
      chat.busy && !chat.permit && h("div", { class: "bones", "aria-hidden": "true" },
        ["long", "mid", "short"].map((size) => h("div", { class: "bone", "data-size": size })))),
    h("div", { class: "composer" },
      (summarize || ideas) && h("div", { class: "acts" }, summarize, ideas),
      h("div", { class: "ask" }, ask,
        chat.busy ? iconButton("stop", t("Dừng"), () => call("stopAi"), { key: "send" })
          : iconButton("send", `${t("Gửi")} (Enter)`, sendQuestion, { key: "send", disabled: !chat.ready })),
      chat.canAct && h("div", { class: "ask-mode" },
        segments("ask-mode", t("AI làm gì với câu này"), [["ask", t("Hỏi")], ["act", t("Thao tác")]], acting ? "act" : "ask", (value) => {
          panel.acting = value === "act";
          renderChat();
        })),
      acting && h("p", { class: "quiet" }, t("AI tự bấm link để xem và điền ô trên mypage. Nút gửi, đặt lịch, hủy, hoặc nút app không chắc thì hỏi bạn trước.")),
      !acting && chat.canAddPages ? h("label", { class: "check" },
        h("input", { type: "checkbox", name: "visited", "data-key": "visited", checked: panel.withPages, onchange: (e) => { panel.withPages = e.target.checked; } }),
        chat.onPage ? t("Kèm các trang đã mở trong phiên này") : t("Kèm các trang mypage đang mở")) : null));
}

const ASK_LINES = 8;
function fitAsk() {
  const box = document.getElementById("ask");
  if (!box) return;
  box.rows = 2;
  while (box.scrollHeight > box.clientHeight && box.rows < ASK_LINES) box.rows++;
}

function sendQuestion() {
  const box = document.getElementById("ask");
  const text = box.value.trim();
  if (!text || !store.chat.ready) return;
  box.value = panel.draft = "";
  fitAsk();
  if (store.chat.canAct && panel.acting) call("act", text);
  else call("ask", text, panel.withPages);
}

// AI dừng lại xin phép. Chỉ cú bấm của người dùng ở đây mới cho nó làm tiếp
function permitBox(permit) {
  return h("section", { class: "permit arrive", role: "alert", "data-key": `permit-${permit.id}` },
    h("p", { class: "need-title" }, permit.title),
    h("p", {}, permit.why),
    h("div", { class: "acts" },
      button(t("Cho làm"), () => call("answerAi", permit.id, true), { main: true, key: "permit-yes" }),
      button(t("Không, dừng lại"), () => call("answerAi", permit.id, false), { key: "permit-no" })));
}

function bubble(message, fresh) {
  const body = message.role === "ai" ? markdown(message.text)
    : message.text.split("\n").map((line) => h("p", { lang: lang(line) }, line));
  if (fresh) {
    body.forEach((block, i) => {
      block.classList.add("arrive");
      block.style.setProperty("--i", Math.min(i, MAX_STEPS * 2));
    });
  }
  return h("div", { class: "bubble prose text", "data-role": message.role },
    message.caption && h("p", { class: "caption clip" }, message.caption), body,
    message.role === "ai" && h("div", { class: "bubble-acts" },
      iconButton("copy", t("Chép câu trả lời"), () => call("copy", message.text), {})));
}

// Câu trả lời mới thì đọc từ đầu, đang chờ thì ở cuối
function settleTalk(talk, chat) {
  const last = [...talk.querySelectorAll('[data-role="ai"], [data-role="news"]')].at(-1);
  if (chat.busy || !last) talk.scrollTop = talk.scrollHeight;
  else talk.scrollTop = last.offsetTop - talk.offsetTop;
}

// --- kéo đổi bề rộng ---
pullable(grip, {
  least: LEAST,
  usual: 360,
  most: MOST,
  grow: -1,
  width: () => chatBox.offsetWidth, // cửa sổ hẹp thì ngăn hẹp hơn số đã lưu
  set: (value) => {
    store.panel.width = value;
    shell.style.setProperty("--chat", `${value}px`);
  },
  keep: () => {
    call("chatWidth", store.panel.width);
    renderChat();
    reportSlot();
  },
});
chatToggle.append(glyph("panel"));
chatToggle.addEventListener("click", () => call("chat", !store.panel.open));
chatBox.addEventListener("keydown", (e) => {
  if (e.key !== "Escape" || e.defaultPrevented || !(panel.list || panel.max)) return;
  if (panel.list) showList(false);
  else maximize();
});
