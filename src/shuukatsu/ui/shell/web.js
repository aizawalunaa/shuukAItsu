"use strict";
// Màn hình mypage: thanh địa chỉ và ô trống cho trang thật.

function under(event) {
  const box = event.currentTarget.getBoundingClientRect();
  return [Math.round(box.left), Math.round(box.bottom + 4)];
}

function menuAt(event, id) {
  call("menu", id, ...under(event));
}

function webTool(icon, label, what, props) {
  return iconButton(icon, label, (e) => call("web", what, ...under(e)), { key: `web-${what}`, ...props });
}

function webScreen(state) {
  const web = state.web;
  return h("div", { class: "web" },
    h("div", { class: "webbar" }),
    h("div", { class: "regbar" }),
    h("div", { class: "notice", role: "alert" }),
    h("div", { class: "slot", id: "slot" }, web && !web.opened && waiting(web)));
}

// Chỉ vẽ lại thanh và thông báo: ô trống phải đứng yên, vì trang thật đang nằm trên nó
function paintWeb(state) {
  const web = state.web;
  const root = document.querySelector(".web");
  if (!web || !root) return;
  paint(root.querySelector(".webbar"),
    button(t("Chi tiết"), () => call("open", web.id), { icon: "list", key: "web-detail", title: t("Về trang chi tiết công ty") }),
    h("span", { class: "split", "aria-hidden": "true" }),
    webTool("back", `${t("Lùi")} (Alt+←)`, "back"),
    webTool("forward", `${t("Tiến")} (Alt+→)`, "forward"),
    webTool("refresh", `${t("Tải lại")} (F5)`, "reload"),
    webTool("home", t("Về trang chủ mypage"), "home"),
    h("div", { class: "address" },
      h("span", { class: "address-lock", "data-secure": web.secure }, glyph(web.secure ? "lock" : "warning")),
      h("span", { class: "clip", lang: lang(web.host || web.name) }, web.host || web.name),
      h("span", { class: "address-title quiet clip", lang: lang(web.title) }, web.title)),
    webTool("key", t("Đăng nhập"), "login"),
    webTool("form", t("Form đăng ký"), "form"),
    webTool("more", t("Tìm trong trang, thu nhỏ, sửa công ty"), "more"),
    h("span", { class: "split", "aria-hidden": "true" }),
    button(t("Tắt mypage"), () => call("web", "close", 0, 0), {
      icon: "close", key: "web-close", title: t("Tắt trình duyệt, về trang chi tiết. Chữ đang gõ dở trên trang sẽ mất."),
    }));
  const reg = root.querySelector(".regbar");
  reg.hidden = !web.registering;
  if (web.registering) paint(reg, registerBar(web));
  const notice = root.querySelector(".notice");
  notice.hidden = !(web.message && web.opened);
  if (notice.dataset.text !== web.message) {
    notice.dataset.text = web.message;
    paint(notice, glyph("warning"), h("p", {}, web.message));
  }
  const slot = root.querySelector(".slot");
  if (web.opened) slot.replaceChildren();
  else paint(slot, waiting(web));
  meter("web", web.percent / 100);
}

function waiting(web) {
  return h("div", { class: "waiting" },
    h("h1", { lang: lang(web.name) }, web.name),
    h("p", { class: "quiet", role: "status" }, web.message || t("Đang mở mypage...")),
    h("div", { class: "bones", "aria-hidden": "true" },
      ["mid", "long", "long", "short"].map((size) => h("div", { class: "bone", "data-size": size }))),
    button(t("Xem trang ngay"), () => call("web", "skip", 0, 0), { key: "web-skip" }));
}
