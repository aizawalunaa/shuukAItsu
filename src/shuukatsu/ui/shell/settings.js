"use strict";
// Trang Cài đặt. Đổi gì là lưu ngay.

// Vài lựa chọn ngắn nằm cạnh nhau. Bên dưới là radio thật, nên mũi tên và trình đọc màn hình dùng được.
function segments(name, label, options, value, pick) {
  return h("div", { class: "segments", role: "radiogroup", "aria-label": label },
    options.map(([key, text]) => h("label", { lang: lang(text) },
      h("input", { type: "radio", name, value: key, checked: key === value, "data-key": `${name}-${key}`, onchange: () => pick(key) }),
      h("span", {}, text))));
}

function choices(name, label, options, value, pick) {
  return h("select", { class: "select", "aria-label": label, "data-key": name, onchange: (e) => pick(e.target.value) },
    options.map(([key, text]) => h("option", { value: key, selected: key === value }, text)));
}

function prefRow(label, hint, ...control) {
  return h("div", { class: "pref" },
    h("div", { class: "pref-words" }, h("p", { class: "pref-name" }, label), hint && h("p", { class: "quiet text" }, hint)),
    h("div", { class: "acts" }, control));
}

function prefBlock(id, title, ...content) {
  return h("section", { class: "block", "aria-labelledby": id },
    h("h2", { id }, title), h("div", { class: "prefs" }, content));
}

function settingsScreen(state) {
  const s = state.settings;
  const set = (name) => (value) => call("setting", name, value);
  return [
    h("header", { class: "head" }, h("div", { class: "head-words" },
      h("h1", {}, t("Cài đặt")), h("p", { class: "quiet" }, t("Đổi gì là app lưu ngay.")))),
    prefBlock("pref-look", t("Hiển thị"),
      prefRow(t("Ngôn ngữ"), t("AI cũng viết bằng ngôn ngữ này từ lần tóm tắt sau. Các bản cũ giữ nguyên."),
        segments("language", t("Ngôn ngữ"), s.languages, s.language, set("language"))),
      prefRow(t("Màu"), "", segments("theme", t("Màu"), s.themes, s.theme, set("theme")))),
    prefBlock("pref-ai", "AI",
      prefRow(t("Dùng AI"), "", segments("provider", t("Dùng AI"), s.providers, s.provider, set("provider"))),
      s.provider === "api"
        ? prefRow(t("Dịch vụ"), s.api ? `${s.api.host}, ${s.api.model}` : t("Chưa nối. Cần địa chỉ, API key và tên model."),
          button(s.api ? t("Sửa") : t("Nối AI"), () => call("setupApi"), { key: "setup-api" }))
        : prefRow(t("Model"), s.loading ? t("Đang hỏi danh sách model...") : "", choices("model", t("Model"), s.models, s.model, set("model"))),
      prefRow(t("Chờ tối đa"), t("Quá thời gian này thì app dừng lệnh AI."), choices("timeout", t("Chờ tối đa"), s.waits, s.timeout, set("timeout"))),
      prefRow(t("Thử AI"), s.provider === "api" ? t("Cho AI đọc một thư mẫu, không kèm dữ liệu nào của bạn.") : t("Gửi một câu cố định, không kèm dữ liệu nào của bạn."),
        s.note.text && h("p", { class: "pref-note text", role: "status", "data-tone": s.note.tone }, s.note.text),
        button(t("Thử"), () => call("testAi"), { key: "test-ai", disabled: s.testing }))),
    prefBlock("pref-data", t("Dữ liệu"),
      prefRow(t("Nơi lưu"), s.folder, button(t("Mở thư mục"), () => call("openData"), { icon: "folder", key: "open-data" })),
      prefRow(t("Sao lưu"),
        `${t("Tự động mỗi ngày một bản, giữ {n} bản.", { n: s.keep })} ${s.newest ? t("Bản mới nhất: {when}.", { when: s.newest }) : t("Chưa có bản nào.")} ${t("Không có mật khẩu và phiên đăng nhập trong đó.")} ${t("Muốn chuyển máy thì mang file này sang rồi bấm Khôi phục ở máy mới.")}`,
        button(t("Sao lưu ra file"), () => call("saveCopy"), { key: "save-copy" }),
        button(t("Khôi phục"), () => call("restoreCopy"), { key: "restore-copy" })),
      prefRow(t("Bộ nhớ đệm trang web"),
        `${t("Giúp mypage mở nhanh hơn. Công ty nào vượt mức thì được dọn ở lần mở app sau, vẫn giữ đăng nhập.")} ${s.cache ? t("Đang dùng {size}.", { size: s.cache }) : ""}`,
        choices("cache_mb", t("Mức cho mỗi công ty"), s.cacheLimits, s.cacheLimit, set("cache_mb")),
        button(t("Dọn ngay"), () => call("clearCache"), { key: "clear-cache" })),
      prefRow(t("Trang lưu để sửa lỗi"), t("Khung các trang mypage và mẫu form app đã đọc, chỉ nằm trên máy này. Quá số ngày này thì tự xóa."),
        choices("scan_days", t("Giữ bao lâu"), s.scanChoices, s.scanDays, set("scan_days"))),
      prefRow(t("Xuất Kho ES"), t("Mọi câu trả lời thành một file chữ."), button(t("Xuất ra file"), () => call("exportAnswers"), { key: "export-answers" }))),
    prefBlock("pref-diagnostics", t("Chẩn đoán"),
      prefRow(t("Ghi log chẩn đoán"), t("Ghi loại lỗi, vị trí trong code, hệ thống mypage, bước bị hỏng và số liệu theo ngày. Không ghi tên công ty, địa chỉ trang, nội dung thư, ID hay mật khẩu. Log chỉ nằm trên máy này và tự xóa sau {n} ngày.", { n: s.diagnostics.days }),
        segments("diagnostics", t("Ghi log chẩn đoán"), [["off", t("Tắt")], ["on", t("Bật")]], s.diagnostics.on ? "on" : "off", (value) => call("diagnostics", value === "on"))),
      prefRow(t("Log đã ghi"), t("Đúng những gì đang nằm trong file."),
        button(t("Xem log"), () => call("viewLog"), { key: "view-log" }),
        button(t("Xóa log"), () => call("clearLog"), { key: "clear-log" })),
      prefRow(t("Báo lỗi"), t("App soạn sẵn bản báo lỗi cho bạn xem và sửa, rồi mở trang GitHub. Bạn tự bấm gửi ở đó, app không tự gửi gì."),
        button(t("Báo lỗi trên GitHub"), () => call("reportBug"), { key: "report-bug" }))),
  ];
}
