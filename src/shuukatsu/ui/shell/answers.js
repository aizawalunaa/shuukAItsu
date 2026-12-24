"use strict";
// Kho ES: danh sách bên trái, câu đang mở bên phải. Gõ tới đâu app lưu tới đó, nút Lưu là để chắc chắn đã lưu.

const answersView = { filter: "", turn: -1, help: "", used: new Map() };
const HOLE = /【要記入[^】]*】|\[đã ẩn\]/g; // chỗ người dùng phải tự điền, giống es.HOLE

function countChars(text) {
  return [...text.replaceAll("\n", "")].length; // ES Nhật đếm cả dấu câu, không đếm xuống dòng
}

function answersScreen() {
  answersView.turn = -1;
  answersView.help = "";
  return h("div", { class: "page" },
    h("header", { class: "head" },
      h("div", { class: "head-words" }, h("h1", {}, t("Kho ES")),
        h("p", { class: "quiet" }, t("Câu trả lời đã viết, để dùng lại cho công ty sau. Gõ tới đâu app lưu tới đó."))),
      button(t("Câu mới"), () => call("newAnswer"), { icon: "add", main: true, key: "new-answer" })),
    h("div", { class: "desk" },
      h("div", { class: "desk-list" },
        h("input", {
          class: "field", type: "search", placeholder: t("Tìm theo công ty, câu hỏi, nội dung"), "aria-label": t("Tìm trong Kho ES"),
          "data-key": "answer-find", value: answersView.filter,
          oninput: (e) => { answersView.filter = e.target.value; paintAnswers(store); },
        }),
        h("div", { id: "answer-rows" })),
      h("div", { class: "desk-edit", id: "answer-edit" })));
}

function answerRow(row, current) {
  return h("li", { "data-item": `answer-${row.id}` },
    h("button", {
      type: "button", class: "answer", "data-key": `answer-${row.id}`, "aria-current": row.id === current ? "true" : undefined,
      onclick: () => call("openAnswer", row.id),
    },
    h("span", { class: "answer-topic clip", lang: lang(row.topic) }, row.topic),
    h("span", { class: "num", "data-over": row.over }, row.count),
    h("span", { class: "answer-about clip", lang: lang(row.company) }, listed(row.company, row.day))));
}

function paintAnswers(state) {
  const data = state.answers;
  const box = document.getElementById("answer-rows");
  if (!data || !box) return;
  const needle = answersView.filter.trim().toLowerCase();
  const found = data.rows.filter((r) => `${r.company}\n${r.topic}\n${r.text}`.toLowerCase().includes(needle));
  paint(box, found.length ? rows("answers", found, (row) => answerRow(row, data.editor?.id), {})
    : h("p", { class: "quiet" }, needle ? t("Không tìm thấy câu trả lời nào.") : t("Chưa có câu nào.")));
  const edit = document.getElementById("answer-edit");
  const turn = data.editor?.turn ?? 0;
  // Mỗi màn hình một nút chính: đang mở một câu thì đó là nút Lưu
  document.querySelector('[data-key="new-answer"]').classList.toggle("btn-main", !data.editor);
  if (answersView.turn !== turn) { // mở câu khác. Cùng một câu thì để yên, không thì mất con trỏ đang gõ
    answersView.turn = turn;
    answersView.help = "";
    paint(edit, data.editor ? editor(data) : h("p", { class: "quiet" }, t("Chọn một câu ở danh sách, hoặc bấm Câu mới.")));
    if (data.editor && !data.editor.id) document.getElementById("answer-topic").focus();
  }
  if (data.editor) {
    tellAnswer(data.editor.state);
    const id = data.editor.id;
    const remove = document.getElementById("answer-delete");
    remove.hidden = !id;
    remove.onclick = () => call("deleteAnswer", id);
    paintHelp(data);
  }
}

function tellAnswer(text, bad = false) {
  const state = document.getElementById("answer-state");
  state.textContent = text;
  state.toggleAttribute("data-bad", bad);
}

function editor({ editor: draft, accounts, questions }) {
  const company = h("select", { class: "select", id: "answer-company" },
    accounts.map(([id, name]) => h("option", { value: id, selected: id === draft.account, lang: lang(name) }, name)));
  const topic = h("input", { class: "field", id: "answer-topic", autocomplete: "off", lang: "ja" });
  const limit = h("input", { class: "field num", id: "answer-limit", type: "number", min: 0, max: 5000, step: 50, placeholder: t("Không giới hạn") });
  const text = h("textarea", { class: "field", id: "answer-text", lang: "ja", spellcheck: "false" });
  const count = h("span", { class: "num", id: "answer-count", role: "status" });
  const holes = h("p", { class: "event-doubt", id: "answer-holes", role: "status" });
  topic.value = draft.topic;
  text.value = draft.text;
  limit.value = draft.limit || "";
  const measure = () => {
    const used = countChars(text.value);
    const most = Number(limit.value);
    const over = most > 0 && used > most;
    count.toggleAttribute("data-over", over);
    count.textContent = over ? t("{used}/{limit} chữ, quá {n} chữ", { used, limit: most, n: used - most })
      : most ? t("{used}/{limit} chữ", { used, limit: most }) : t("{n} chữ", { n: used });
    const left = text.value.match(HOLE)?.length;
    holes.hidden = !left;
    holes.textContent = left ? t("Còn {n} chỗ bạn phải tự điền: 【要記入】 hoặc {hidden}.", { n: left, hidden: store.answers.hidden }) : "";
    freshenHelp();
  };
  const send = () => {
    measure();
    tellAnswer(t("Đang lưu..."));
    call("editAnswer", draft.turn, Number(company.value), topic.value, Math.round(Number(limit.value)) || 0, text.value);
  };
  const save = () => {
    const empty = [topic, text].find((field) => !field.value.trim());
    if (!empty) return call("saveAnswer", draft.turn);
    tellAnswer(empty === topic ? t("Chưa có câu hỏi nên chưa lưu được.") : t("Chưa có câu trả lời nên chưa lưu được."), true);
    empty.focus();
  };
  for (const field of [topic, limit, text]) field.addEventListener("input", send);
  company.addEventListener("change", send);
  measure();
  return h("form", { class: "form", onsubmit: (e) => e.preventDefault(), onkeydown: onSaveKey(save) },
    labelled(t("Câu hỏi"), topic,
      h("div", { class: "hints" }, questions.map((name) => h("button", {
        type: "button", class: "chip", lang: "ja", onclick: () => { topic.value = name; send(); text.focus(); },
      }, name)))),
    h("div", { class: "form-pair" }, labelled(t("Công ty"), company), labelled(t("Giới hạn chữ"), limit)),
    h("div", { class: "help-beside" }, labelled(t("Trả lời"), text)),
    h("div", { class: "form-foot" }, count, h("span", { class: "quiet", id: "answer-state", role: "status" }),
      iconButton("copy", t("Chép câu trả lời"), () => call("copy", text.value), { key: "answer-copy" }),
      h("button", { type: "button", class: "icon", id: "answer-delete", title: t("Xóa câu này"), "aria-label": t("Xóa câu này") }, glyph("delete")),
      h("div", { class: "acts" },
        button(t("Đóng"), () => call("closeAnswer"), { key: "answer-close", title: t("Đóng câu này, chữ đã viết vẫn được giữ") }),
        button(t("Lưu"), save, { main: true, key: "answer-save", title: `${t("Lưu")} (Ctrl+S)` }))),
    holes,
    h("section", { class: "help", id: "answer-help", "aria-label": t("Nhờ AI") }));
}

// Nhãn, ô nhập, rồi phần giải thích bên dưới
function labelled(label, field, ...below) {
  return h("div", { class: "labelled" }, h("label", { for: field.id, lang: lang(label) }, label), field, below);
}

// --- nhờ AI. AI không tự sửa bài: mỗi gợi ý vào bài khi người dùng bấm, và lấy ra lại được ---
function askHelp(kind) {
  const { editor: draft, rows: all } = store.answers;
  const [topic, limit, text] = ["topic", "limit", "text"].map((name) => document.getElementById(`answer-${name}`));
  const written = text.value.trim();
  const most = Number(limit.value);
  const stop = !topic.value.trim() ? [topic, t("Ghi câu hỏi trước, để AI biết bài trả lời cho câu nào.")]
    : kind !== "draft" && !written ? [text, t("Chưa có câu trả lời để AI đọc.")]
    : kind === "fit" && !(most > 0) ? [limit, t("Ghi giới hạn chữ trước.")]
    : kind === "fit" && countChars(text.value) <= most ? [text, t("Bài đã vừa giới hạn.")]
    : kind === "draft" && !written && !all.some((row) => row.id !== draft.id) ? [text, t("Kho chưa có câu nào khác để AI dựa vào. Ghi vài ý của bạn vào ô trả lời trước.")]
    : null;
  if (!stop) return call("helpAnswer", draft.turn, kind);
  tellAnswer(stop[1], true);
  stop[0].focus();
}

function paintHelp({ editor: draft, help }) {
  const now = JSON.stringify([draft.turn, help]);
  if (answersView.help === now) return; // đang gõ thì mỗi lần lưu lại vẽ một lần, để yên cho khỏi nháy
  const old = answersView.help;
  answersView.help = now;
  if (answersView.found !== help.found?.id) answersView.used.clear();
  answersView.found = help.found?.id;
  const waiting = Boolean(help.busy || help.elsewhere);
  paint(document.getElementById("answer-help"),
    h("div", { class: "help-ask" }, h("span", { class: "quiet" }, t("Nhờ AI")),
      [["review", t("Góp ý")], ["fit", t("Rút cho vừa số chữ")], ["draft", t("Soạn nháp")]].map(([kind, label]) =>
        button(label, () => askHelp(kind), { key: `help-${kind}`, disabled: waiting }))),
    help.elsewhere && h("p", { class: "quiet" }, t("AI đang làm ở câu khác. Xong thì bạn nhờ tiếp được.")),
    help.asking && consent(draft.turn, help),
    help.busy && h("div", { class: "help-wait" },
      h("div", { class: "help-ask" }, h("p", { class: "quiet", role: "status" }, t("AI đang viết, thường mất 10-60 giây. Bạn cứ làm việc khác.")),
        button(t("Dừng"), () => call("stopHelp"), { icon: "stop", key: "help-stop" })),
      h("div", { class: "bones", "aria-hidden": "true" }, ["long", "mid", "short"].map((size) => h("div", { class: "bone", "data-size": size })))),
    help.found && (help.found.note ? h("p", { class: "problem", role: "status" }, help.found.note) : helpResult(draft.turn, help.found)));
  freshenHelp();
  // Vừa bấm hay vừa có kết quả ở đúng câu này thì đưa phần mới vào tầm nhìn, mở câu khác thì không cuộn
  if (old?.startsWith(`[${draft.turn},`)) document.querySelector(".help > :nth-child(2)")?.scrollIntoView({ block: "nearest" });
}

function consent(turn, { provider }) {
  return h("div", { class: "help-box" },
    h("strong", {}, t("Gửi nội dung ES cho {name}?", { name: provider })),
    h("p", {}, t("App gửi câu đang mở và những gì app đã lưu về công ty. Khi soạn nháp thì gửi thêm các câu khác trong Kho ES.")),
    h("p", { class: "quiet" }, t("Tên, ngày sinh, liên lạc trong Hồ sơ, login ID và mật khẩu được che trước khi gửi. App chỉ hỏi lần đầu, hoặc khi bạn đổi AI.")),
    h("div", { class: "acts" },
      button(t("Đồng ý gửi"), () => call("agreeHelp", turn, true), { key: "help-yes" }),
      button(t("Không gửi"), () => call("agreeHelp", turn, false), { key: "help-no" })));
}

function helpResult(turn, found) {
  const title = { review: t("Góp ý"), fit: t("Bản rút gọn"), draft: t("Bản nháp") }[found.kind];
  return h("div", { class: "help-found arrive" },
    h("div", { class: "help-head" }, h("h2", {}, title),
      iconButton("close", t("Bỏ kết quả này"), () => call("closeHelp", turn), { key: "help-close" })),
    found.kind === "review" ? !found.notes.length && h("p", { class: "quiet" }, t("AI không thấy chỗ nào cần sửa."))
      : helpVersion(turn, found),
    found.notes.length > 0 && [
      found.kind !== "review" && h("h3", {}, found.kind === "fit" ? t("Ý đã bỏ") : t("Lấy từ bài nào")),
      h("ol", { class: "help-notes" }, found.notes.map(helpNote)),
    ],
    found.missing.length > 0 && [h("h3", {}, t("Bạn nên bổ sung")), h("ul", { class: "help-missing" }, found.missing.map((text) => h("li", { lang: lang(text) }, text)))],
    found.kind === "draft" && h("p", { class: "quiet" }, t("Đọc lại và viết bằng lời của bạn: nhiều công ty hỏi sâu ES khi phỏng vấn.")));
}

const doubtLines = (doubts) => doubts.map((text) => h("p", { class: "event-doubt" }, text));

function helpVersion(turn, found) {
  return h("div", { class: "help-box" },
    h("p", { class: "help-text", lang: "ja" }, found.text),
    h("p", { class: "quiet num" }, t("{n} chữ", { n: found.count })),
    found.holes > 0 && h("p", { class: "event-doubt" }, t("Còn {n} chỗ bạn phải tự điền: 【要記入】 hoặc {hidden}.", { n: found.holes, hidden: store.answers.hidden })),
    doubtLines(found.doubts),
    h("div", { class: "acts" },
      swapButton("all", null, found.text, t("Thay vào bài")),
      button(t("Lưu thành câu mới"), () => call("keepHelp", turn), { key: "help-keep" }),
      iconButton("copy", t("Chép bản này"), () => call("copy", found.text), { key: "help-copy" })));
}

function helpNote(note, i) {
  const quote = note.found && !note.source ? h("button", {
    type: "button", class: "help-quote", lang: "ja", title: t("Chỉ chỗ này trong bài"), "data-key": `quote-${i}`,
    onclick: () => pointAt(answersView.used.has(i) ? note.fix : note.quote),
  }, note.quote) : h("p", { class: "help-quote", lang: "ja" }, note.quote);
  return h("li", {}, quote,
    note.fix && h("p", { class: "help-text", lang: "ja" }, note.fix),
    note.why && h("p", { class: "help-why", lang: lang(note.why) }, note.why),
    note.source && h("p", { class: "quiet" }, t("Từ: {name}", { name: note.source })),
    !note.found && h("p", { class: "event-doubt" }, t("App không thấy đoạn này trong bài.")),
    doubtLines(note.doubts),
    note.fix && note.found && h("div", { class: "acts" }, swapButton(i, note.quote, note.fix, t("Dùng"))));
}

// Nút đưa một đoạn vào bài. Bấm lần nữa thì trả lại đoạn cũ. from trống là thay cả bài.
function swapButton(id, from, to, label) {
  const node = button(label, () => {
    const text = document.getElementById("answer-text");
    const back = answersView.used.get(id);
    const [old, next] = back === undefined ? [from ?? text.value, to] : [to, back];
    if (!put(text, old, next)) return;
    if (back === undefined) answersView.used.set(id, old);
    else answersView.used.delete(id);
    freshenHelp();
  }, { key: `help-use-${id}` });
  node.classList.add("help-use");
  node.refresh = (value) => {
    const used = answersView.used.has(id);
    node.disabled = used ? !value.includes(to) : from !== null && !value.includes(from);
    node.title = !node.disabled ? "" : t("Đoạn này trong bài đã đổi");
    node.lastChild.textContent = used ? t("Hoàn tác") : label;
  };
  return node;
}

function freshenHelp() {
  const text = document.getElementById("answer-text");
  if (text) for (const node of document.querySelectorAll(".help-use")) node.refresh(text.value);
}

function pointAt(part) {
  const text = document.getElementById("answer-text");
  const at = text.value.indexOf(part);
  if (at < 0) return false;
  text.blur(); // focus lại thì trình duyệt mới cuộn tới đoạn được chọn
  text.setSelectionRange(at, at + part.length);
  text.focus();
  return true;
}

// Qua execCommand thì Ctrl+Z của ô nhập vẫn lùi lại được
function put(text, from, to) {
  if (!pointAt(from)) return false;
  const at = text.selectionStart;
  if (!document.execCommand(to ? "insertText" : "delete", false, to)) {
    text.setRangeText(to);
    text.dispatchEvent(new Event("input"));
  }
  text.setSelectionRange(at, at + to.length);
  return true;
}
