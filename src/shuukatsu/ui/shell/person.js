"use strict";
// Hồ sơ để điền form đăng ký. Dựng một lần khi mở trang, sau đó chỉ đổi các dòng cảnh báo.

function personScreen(state) {
  const data = state.person;
  const save = () => call("savePerson");
  return h("div", { class: "page", onkeydown: onSaveKey(save) },
    h("header", { class: "head" }, h("div", { class: "head-words" },
      h("h1", {}, t("Hồ sơ")),
      h("p", { class: "quiet text" }, t("Nhập một lần. Mở form đăng ký của công ty nào thì app tự điền các ô khớp với hồ sơ, bạn xem lại rồi tự bấm nút.")),
      h("p", { class: "quiet text" }, t("Hồ sơ nằm trên máy này, không gửi cho AI. Đừng ghi mật khẩu ở đây. Gõ tới đâu app lưu tới đó.")))),
    data.sections.map((section, i) => h("section", { class: "sheet", "aria-labelledby": `sheet-${i}`, "data-home": section.home },
      h("div", { class: "sheet-head" }, h("h2", { id: `sheet-${i}`, lang: lang(section.title) }, section.title),
        section.home && h("label", { class: "check" },
          h("input", { type: "checkbox", id: "home-same", checked: data.same, onchange: (e) => { homeSame(e.target.checked); editPerson("home_same", e.target.checked ? "1" : ""); } }),
          h("span", {}, t("Giống 現住所")))),
      h("div", { class: "sheet-fields" }, section.fields.map(personField)))),
    h("div", { class: "save-bar" },
      h("span", { class: "quiet", id: "person-state", role: "status" }),
      button(t("Lưu"), save, { main: true, key: "person-save", title: `${t("Lưu")} (Ctrl+S)` })));
}

function editPerson(key, value) {
  document.getElementById("person-state").textContent = t("Đang lưu...");
  call("person", key, value);
}

function personField(field) {
  const id = `person-${field.key}`;
  const input = h(field.long ? "textarea" : "input", {
    class: "field", id, autocomplete: "off", spellcheck: "false", placeholder: field.example, lang: "ja",
    "aria-describedby": `${id}-note`, oninput: (e) => editPerson(field.key, e.target.value),
  });
  input.value = field.value;
  return h("div", { class: "labelled", "data-long": field.long },
    h("label", { for: id, lang: lang(field.label) }, field.label), input,
    h("p", { class: "hint", id: `${id}-note`, "data-hint": field.hint }, field.hint));
}

function homeSame(same) {
  for (const field of document.querySelectorAll('[data-home] .field')) field.disabled = same;
}

function paintPerson(state) {
  const { notes, saves } = state.personNotes || { notes: {}, saves: 0 };
  document.getElementById("person-state").textContent = saves ? t("Đã lưu") : "";
  for (const note of document.querySelectorAll(".sheet .hint")) {
    const problem = notes[note.id.slice("person-".length, -"-note".length)] || "";
    note.textContent = problem || note.dataset.hint || "";
    note.toggleAttribute("data-bad", Boolean(problem));
  }
  if (document.getElementById("home-same")) homeSame(document.getElementById("home-same").checked);
}
