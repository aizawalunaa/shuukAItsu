"use strict";
// Khung nổi trên màn hình đang mở: thư mục, thêm sự kiện. Chỉ gửi lại khi người dùng bấm lưu.

const formBox = document.getElementById("form-box");

// save trả về false là còn thiếu, khung vẫn mở
function openForm({ title, submit, save, focus, wide }, ...body) {
  formBox.setAttribute("aria-label", title);
  formBox.toggleAttribute("data-wide", Boolean(wide));
  formBox.replaceChildren(h("form", { class: "form", novalidate: true, onsubmit: (e) => { e.preventDefault(); if (save() !== false) formBox.close(); } },
    h("h2", {}, title), body,
    h("div", { class: "acts modal-foot" },
      button(t("Hủy"), () => formBox.close(), { key: "form-cancel" }),
      h("button", { type: "submit", class: "btn btn-main", "data-key": "form-save" }, submit))));
  if (!formBox.open) formBox.showModal();
  focus.focus();
}

// Ô nhập có chỗ báo thiếu ngay bên dưới, gõ lại thì lời báo mất
function checked(field) {
  const problem = h("p", { class: "problem", id: `${field.id}-problem`, role: "alert" });
  field.setAttribute("aria-describedby", problem.id);
  field.addEventListener("input", () => { problem.textContent = ""; });
  const refuse = (text) => { problem.textContent = text; field.focus(); return false; };
  return [problem, refuse];
}

// Đóng bằng cách nào cũng qua đây: lưu, hủy, Esc, bấm ra ngoài
formBox.addEventListener("close", () => {
  formBox.replaceChildren();
  call("formClosed");
});
let pressedOutside = false; // kéo chọn chữ rồi thả ở ngoài thì không tính là bấm ra ngoài
formBox.addEventListener("pointerdown", (e) => { pressedOutside = e.target === formBox; });
formBox.addEventListener("click", (e) => { if (pressedOutside && e.target === formBox) formBox.close(); });

/* --- thư mục --- */
function pickRow(row, on, folders, id) {
  const now = row.folder !== id && folders.find((f) => f.id === row.folder);
  return h("li", {}, h("label", { class: "pick-row" },
    h("input", { type: "checkbox", value: row.id, checked: on }),
    h("span", { class: "tile", "aria-hidden": "true", lang: lang(row.initial) }, row.initial),
    h("span", { class: "clip", lang: lang(row.name) }, row.name),
    now && h("span", { class: "quiet clip" }, t("đang ở {folder}", { folder: now.name }))));
}

// id 0 là thư mục mới, tick là công ty được chọn sẵn
function folderForm({ id, tick }) {
  const { rows: companies, folders } = store.list;
  const folder = folders.find((f) => f.id === id);
  const name = h("input", {
    class: "field", id: "folder-name", autocomplete: "off", spellcheck: "false", maxlength: 60,
    value: folder?.name, placeholder: t("vd Ô tô, IT, Hóa chất"),
  });
  const [problem, refuse] = checked(name);
  const count = h("span", { class: "quiet", role: "status" });
  const list = h("ul", { class: "pick-list", "aria-label": t("Công ty", { n: 2 }) },
    companies.map((row) => pickRow(row, folder ? row.folder === id : row.id === tick, folders, id)));
  const chosen = () => [...list.querySelectorAll("input:checked")].map((box) => Number(box.value));
  const say = () => { count.textContent = t("Đã chọn {n}", { n: chosen().length }); };
  list.addEventListener("change", say);
  say();
  openForm({
    title: folder ? t("Sửa thư mục") : t("Thư mục mới"), submit: folder ? t("Lưu") : t("Tạo thư mục"), focus: name,
    save: () => (name.value.trim() ? call("saveFolder", id, name.value, chosen()) : refuse(t("Cần có tên thư mục."))),
  },
  labelled(t("Tên thư mục"), name, problem),
  h("div", { class: "pick-block" },
    h("div", { class: "pick-head" }, h("span", {}, t("Công ty", { n: 2 })), count), list));
}

/* --- lịch tháng --- */
// Không dùng ô ngày của Chromium: nó luôn ghi tháng trước ngày sau và AM/PM, bất kể ngôn ngữ của app.
const pad = (n) => String(n).padStart(2, "0");
const isoDay = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const daysLater = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
function monthsLater(d, n) {
  const last = new Date(d.getFullYear(), d.getMonth() + n + 1, 0);
  return new Date(last.getFullYear(), last.getMonth(), Math.min(d.getDate(), last.getDate()));
}
const DAY_KEYS = {
  ArrowLeft: (d) => daysLater(d, -1), ArrowRight: (d) => daysLater(d, 1),
  ArrowUp: (d) => daysLater(d, -7), ArrowDown: (d) => daysLater(d, 7),
  PageUp: (d) => monthsLater(d, -1), PageDown: (d) => monthsLater(d, 1),
};

function calendar() {
  let day = new Date();
  const today = isoDay(day);
  const inWords = (d, how) => d.toLocaleDateString(words.language, how);
  const month = h("span", { class: "month-name", "aria-live": "polite" });
  const grid = h("div", { class: "month-days" });
  const box = h("div", { class: "month", role: "group", "aria-label": t("Ngày") },
    h("div", { class: "month-head" },
      iconButton("back", t("Tháng trước"), () => pick(monthsLater(day, -1)), { key: "month-back" }), month,
      iconButton("forward", t("Tháng sau"), () => pick(monthsLater(day, 1)), { key: "month-next" })),
    grid);
  function pick(next, focus) {
    day = next;
    month.textContent = inWords(day, { month: "long", year: "numeric" });
    const first = new Date(day.getFullYear(), day.getMonth(), 1);
    const start = daysLater(first, -((first.getDay() + 6) % 7)); // tuần bắt đầu từ thứ Hai
    const all = Array.from({ length: 42 }, (_, i) => daysLater(start, i));
    grid.replaceChildren(
      ...all.slice(0, 7).map((d) => h("span", { class: "month-week", "aria-hidden": "true" }, inWords(d, { weekday: words.language === "vi" ? "narrow" : "short" }))),
      ...all.map((d) => {
        const on = isoDay(d) === isoDay(day);
        return h("button", {
          type: "button", class: "month-day num", "data-day": isoDay(d), tabindex: on ? 0 : -1, "aria-pressed": String(on),
          "aria-current": isoDay(d) === today && "date", "data-other": d.getMonth() !== day.getMonth(),
          "aria-label": inWords(d, { dateStyle: "full" }), onclick: () => pick(d, true),
        }, String(d.getDate()));
      }));
    if (focus) grid.querySelector('[aria-pressed="true"]').focus();
  }
  grid.addEventListener("keydown", (e) => {
    const move = DAY_KEYS[e.key];
    if (!move) return;
    e.preventDefault();
    pick(move(day), true);
  });
  pick(day);
  return [box, () => isoDay(day)];
}

// "9", "930", "9:30", "９：３０" đều được. Trống là cả ngày, null là không hiểu
function readTime(text) {
  const clean = text.normalize("NFKC").trim();
  if (!clean) return "";
  const [, hour, minute = "00"] = clean.match(/^(\d{1,2})(?::?(\d{2}))?$/) || [];
  return hour && Number(hour) < 24 && Number(minute) < 60 ? `${pad(Number(hour))}:${minute}` : null;
}

/* --- thêm sự kiện --- */
function eventForm({ account, kinds, topics, tracks }) {
  const title = h("input", { class: "field", id: "event-title", autocomplete: "off", spellcheck: "false", maxlength: 200, placeholder: t("vd Nộp ES, 一次面接") });
  const company = h("select", { class: "select", id: "event-company" },
    store.list.rows.map((row) => h("option", { value: row.id, selected: row.id === account, lang: lang(row.name) }, row.name)));
  const time = h("input", { class: "field num", id: "event-time", autocomplete: "off", maxlength: 5, placeholder: t("vd 14:30") });
  const [noTitle, needTitle] = checked(title);
  const [noTime, needTime] = checked(time);
  const [month, day] = calendar();
  const picked = { kind: kinds[0][0], topic: topics[0][0], track: "" };
  const choose = (name, label, options) => h("div", { class: "labelled" },
    h("span", { class: "pick-head", "aria-hidden": "true" }, label),
    segments(`event-${name}`, label, options, picked[name], (value) => { picked[name] = value; }));
  openForm({
    title: t("Thêm sự kiện"), submit: t("Thêm"), focus: title, wide: true,
    save: () => {
      const at = readTime(time.value);
      if (!title.value.trim()) return needTitle(t("Cần ghi việc gì."));
      if (at === null) return needTime(t("Ghi giờ như 14:30."));
      return call("saveEvent", Number(company.value), title.value, picked.kind, picked.topic, picked.track, day(), at);
    },
  },
  h("div", { class: "form-sides" },
    h("div", { class: "form" },
      labelled(t("Việc"), title, noTitle), labelled(t("Công ty"), company),
      choose("kind", t("Loại"), kinds), choose("topic", t("Nhóm"), topics), choose("track", t("Khối"), tracks)),
    h("div", { class: "form" },
      h("div", { class: "labelled" }, h("span", { class: "pick-head", "aria-hidden": "true" }, t("Ngày")), month),
      labelled(t("Giờ, để trống nếu không có"), time, noTime))));
}
