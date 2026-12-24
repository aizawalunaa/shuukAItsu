"use strict";
// Đăng ký tài khoản mới: nơi bắt đầu, và thanh thao tác trên mypage đang đăng ký dở.

function registerScreen() {
  const name = h("input", { class: "field", id: "register-name", autocomplete: "off", placeholder: "株式会社...", lang: "ja" });
  const url = h("input", { class: "field", id: "register-url", type: "url", autocomplete: "off", spellcheck: "false", placeholder: "https://..." });
  return h("div", { class: "page" },
    h("header", { class: "head" }, h("div", { class: "head-words" },
      h("h1", {}, t("Đăng ký mới")),
      h("p", { class: "quiet text" }, t("Dán link đăng ký, app mở form và điền theo Hồ sơ. Bạn xem lại, điền ô viền cam, tự bấm 次へ và 登録.")),
      h("p", { class: "quiet text" }, t("App tự lưu mẫu form của từng bước để lần sau điền đúng hơn. Mẫu chỉ nằm trên máy và không có nội dung bạn điền.")))),
    h("div", { id: "register-empty" }),
    h("form", { class: "form form-short", novalidate: true, onsubmit: (e) => { e.preventDefault(); call("register", name.value, url.value); } },
      labelled(t("Tên công ty"), name),
      labelled(t("Link"), url, h("p", { class: "hint" }, t("Trang đăng ký, hoặc trang có nút 新規登録."))),
      h("p", { class: "problem", id: "register-problem", role: "alert" }),
      h("div", {}, h("button", { type: "submit", class: "btn btn-main" }, t("Mở form đăng ký")))),
    h("div", { id: "register-waiting" }));
}

function paintRegister(state) {
  const data = state.register;
  if (!data) return;
  paint(document.getElementById("register-empty"), data.noPerson && h("div", { class: "needs banner" },
    h("p", {}, t("Hồ sơ còn trống nên app chưa điền được gì.")),
    button(t("Nhập hồ sơ trước"), () => call("go", "person"), { key: "to-person" })));
  document.getElementById("register-problem").textContent = data.problem;
  paint(document.getElementById("register-waiting"), data.waiting.length > 0 && h("section", { class: "block", "aria-labelledby": "waiting-title" },
    h("div", { class: "block-head" }, h("h2", { id: "waiting-title" }, t("Đang đăng ký"))),
    rows("waiting", data.waiting, (row) => h("li", { class: "member", "data-item": `waiting-${row.id}` },
      h("div", { class: "member-words" }, h("span", { class: "member-name clip", lang: lang(row.name) }, row.name), h("span", { class: "quiet" }, row.samples)),
      h("div", { class: "acts" },
        button(t("Mở tiếp"), () => call("mypage", row.id), { key: `resume-${row.id}` }),
        button(t("Đăng ký xong"), () => call("finishRegister", row.id), { key: `finish-${row.id}` }),
        iconButton("delete", t("Bỏ, xóa khỏi app"), () => call("dropRegister", row.id), { key: `drop-${row.id}` }))), { class: "members-list" })));
}

function registerBar(web) {
  return [
    h("p", { class: "quiet clip" }, sentences(t("Đang đăng ký"), web.samples)),
    button(t("Điền lại"), () => call("web", "fill", 0, 0), { key: "web-fill", title: t("Điền hồ sơ vào các ô còn trống") }),
    button(t("Link email"), () => call("web", "link", 0, 0), { key: "web-link", title: t("Mở link đăng ký site gửi qua email") }),
    button(t("Lưu mẫu"), () => call("web", "sample", 0, 0), { key: "web-sample", title: t("App tự lưu khi trang có form. Bấm nếu số mẫu không tăng") }),
    button(t("Đăng ký xong"), () => call("web", "finish", 0, 0), { key: "web-finish", main: true, title: t("Nhập ID và mật khẩu vừa tạo") }),
  ];
}
