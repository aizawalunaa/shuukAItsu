"use strict";
// Tay kéo đổi bề rộng: cột công ty bên trái và ngăn AI bên phải. Kéo chuột, phím mũi tên,
// bấm đúp để về cỡ mặc định. Python chỉ được báo khi đã thả tay.

const sideGrip = document.getElementById("side-grip");
const SIDE = { least: 200, usual: 264, most: 480 };

// grow: 1 nếu kéo sang phải thì rộng ra, -1 nếu kéo sang trái thì rộng ra
function pullable(handle, { least, usual, most, grow, width, set, keep }) {
  let start = null;
  const apply = (value) => {
    set(Math.round(Math.max(least, Math.min(value, most))));
    handle.setAttribute("aria-valuenow", width());
  };
  handle.setAttribute("aria-valuemin", least);
  handle.setAttribute("aria-valuemax", most);
  handle.addEventListener("pointerdown", (e) => {
    if (e.button) return;
    handle.setPointerCapture(e.pointerId);
    start = { x: e.clientX, width: width() };
    handle.dataset.held = "";
    shell.dataset.pulling = "";
  });
  handle.addEventListener("pointermove", (e) => {
    if (start) apply(start.width + (e.clientX - start.x) * grow);
  });
  handle.addEventListener("lostpointercapture", () => {
    if (!start) return;
    start = null;
    delete handle.dataset.held;
    delete shell.dataset.pulling;
    keep();
  });
  handle.addEventListener("dblclick", () => { apply(usual); keep(); });
  handle.addEventListener("keydown", (e) => {
    const step = { ArrowLeft: -24, ArrowRight: 24 }[e.key];
    if (!step) return;
    e.preventDefault();
    apply(width() + step * grow);
    keep();
  });
}

function placeSideWidth() {
  root.style.setProperty("--side", `${store.panel.side}px`);
  sideGrip.setAttribute("aria-valuenow", store.panel.side);
  sideGrip.ariaLabel = t("Kéo để đổi bề rộng cột công ty");
}

pullable(sideGrip, {
  ...SIDE,
  grow: 1,
  width: () => document.getElementById("side").offsetWidth, // cửa sổ hẹp thì cột hẹp hơn số đã lưu
  set: (value) => { store.panel.side = value; placeSideWidth(); },
  keep: () => { call("sideWidth", store.panel.side); renderChat(); reportSlot(); },
});
