"use strict";
// Cột trái: hai trang chính, danh sách công ty chia theo thư mục, các trang còn lại, và ô tìm công ty.

const TOP_PAGES = [
  ["home", "Sự kiện sắp tới", "calendar", "Ctrl+1"],
  ["dashboard", "Dashboard", "dashboard", "Ctrl+2"],
];
const PAGES = [
  ["answers", "Kho ES", "notes", "Ctrl+3"],
  ["person", "Hồ sơ", "person", "Ctrl+4"],
  ["register", "Đăng ký mới", "edit", "Ctrl+5"],
  ["settings", "Cài đặt", "settings", "Ctrl+,"],
];
const companyList = document.getElementById("companies");
const find = document.getElementById("find");

function navButton([page, label, icon, keys], count) {
  return h("li", {}, h("button", {
    type: "button", class: "nav", title: `${t(label)} (${keys})`, "data-key": `nav-${page}`,
    "aria-current": store.page.name === page ? "page" : undefined, onclick: () => call("go", page),
  }, glyph(icon), h("span", { class: "nav-label" }, t(label)),
  count > 0 && h("span", { class: "count num", "aria-label": t("{n} việc gấp", { n: count }) }, count)));
}

function companyRow(row) {
  const selected = row.id === store.list.selected;
  return h("li", { "data-item": `company-${row.id}` },
    h("button", {
      type: "button", class: "company", "data-mark": row.mark, "data-id": row.id, "data-key": `company-${row.id}`,
      "aria-current": selected ? "page" : undefined, title: `${row.name}\n${row.text}${row.note ? `\n${row.note}` : ""}`,
      onclick: () => call("open", row.id),
      oncontextmenu: (e) => { e.preventDefault(); call("menu", row.id, Math.round(e.clientX), Math.round(e.clientY)); },
    },
    h("span", { class: "tile", "aria-hidden": "true", lang: lang(row.initial) }, row.initial, h("i", { class: "dot" })),
    h("span", { class: "company-words" },
      h("span", { class: "company-name" },
        h("span", { class: "clip", lang: lang(row.name) }, row.name),
        row.favorite && h("span", { class: "company-star" }, glyph("star"), h("span", { class: "unseen" }, t("yêu thích")))),
      h("span", { class: "company-text clip", lang: lang(row.text) }, row.text))));
}

// Thư mục đang đóng thì chấm của nó mang trạng thái gấp nhất trong các công ty bên trong
const LOUD = ["you", "soon", "busy", "news"];
function folderMark(rows) {
  return LOUD.find((mark) => rows.some((row) => row.mark === mark)) || "quiet";
}

function folderGroup(folder, rows, searching) {
  const open = folder.open || searching;
  const mark = open ? "quiet" : folderMark(rows);
  const menu = (e, x, y) => { e.preventDefault(); call("folderMenu", folder.id, Math.round(x), Math.round(y)); };
  return h("li", { class: "group", "data-folder": folder.id },
    h("div", { class: "folder" },
      h("button", {
        type: "button", class: "folder-head", "aria-expanded": String(open), "data-key": `folder-${folder.id}`, "data-mark": mark,
        "data-id": folder.id, title: t("{name}: {n} công ty", { name: folder.name, n: rows.length }),
        onclick: () => !searching && call("openFolder", folder.id, !folder.open),
        oncontextmenu: (e) => menu(e, e.clientX, e.clientY),
      }, h("span", { class: "chevron", "aria-hidden": "true" }), h("span", { class: "folder-tile" }, glyph("folder"), h("i", { class: "dot" })),
      h("span", { class: "folder-name clip", lang: lang(folder.name) }, folder.name),
      h("span", { class: "folder-count num" }, rows.length)),
      iconButton("more", t("Đổi tên, chọn công ty, bỏ thư mục {name}", { name: folder.name }), (e) => menu(e, ...under(e)), { key: `folder-more-${folder.id}` })),
    open && h("ul", { class: "members", "aria-label": folder.name },
      rows.length ? rows.map(companyRow) : h("li", { class: "side-none side-wide" }, t("Kéo công ty vào đây."))));
}

function matches(row) {
  const folder = store.list.folders.find((f) => f.id === row.folder);
  return `${row.name}\n${row.note}\n${folder?.name || ""}`.toLocaleLowerCase().includes(find.value.trim().toLocaleLowerCase());
}

function renderSide() {
  const { rows: all, folders } = store.list;
  const searching = Boolean(find.value.trim());
  const list = all.filter(matches);
  const inside = (id) => list.filter((row) => row.folder === id);
  const loose = inside(0);
  const groups = folders.filter((f) => !searching || inside(f.id).length).map((f) => folderGroup(f, inside(f.id), searching));
  paint(document.getElementById("side-home"), TOP_PAGES.map((page) => navButton(page, page[0] === "home" ? store.home.urgent.length : 0)));
  paint(document.getElementById("side-head"), h("h2", {}, t("Công ty", { n: 2 })), h("div", { class: "acts acts-tight" },
    iconButton("newFolder", t("Tạo thư mục, gom các công ty cùng ngành"), () => call("newFolder", 0), { key: "side-folder" }),
    iconButton("import", t("Import từ Excel"), () => call("importExcel"), { key: "side-import" }),
    iconButton("add", t("Thêm công ty đã có tài khoản"), () => call("add"), { key: "side-add" })));
  if (searching && !list.length) {
    paint(companyList, h("li", { class: "side-none side-wide" }, t("Không có công ty nào khớp “{text}”.", { text: find.value.trim() })));
  } else {
    paint(companyList, groups, (loose.length > 0 || groups.length > 0) && h("li", { class: "group", "data-folder": 0 },
      h("ul", { class: "members", "aria-label": t("Công ty chưa vào thư mục nào") }, loose.map(companyRow))));
  }
  paint(document.getElementById("pages"), PAGES.map((page) => navButton(page)));
}

// --- kéo công ty vào thư mục ---
const DRAG_FROM = 8; // rê quá chừng này mới tính là kéo, không thì là bấm
const drag = { id: 0, x: 0, y: 0, ghost: null, over: null, dropped: false };

// Không dùng elementFromPoint: lúc đang chuyển cảnh, lớp phủ của trình duyệt che hết cột bên
function folderAt(x, y) {
  const holds = (node) => {
    const box = node.getBoundingClientRect();
    return x >= box.left && x < box.right && y >= box.top && y < box.bottom;
  };
  return (holds(companyList) && [...companyList.querySelectorAll("[data-folder]")].find(holds)) || null;
}
function endDrag() {
  drag.ghost?.remove();
  drag.over?.removeAttribute("data-over");
  shell.removeAttribute("data-dragging");
  Object.assign(drag, { id: 0, ghost: null, over: null });
}
companyList.addEventListener("pointerdown", (e) => {
  const row = e.target.closest(".company");
  drag.dropped = false;
  if (row && !e.button && store.list.folders.length) Object.assign(drag, { id: Number(row.dataset.id), x: e.clientX, y: e.clientY });
});
addEventListener("pointermove", (e) => {
  if (!drag.id) return;
  if (!drag.ghost) {
    if (Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < DRAG_FROM) return;
    const row = store.list.rows.find((r) => r.id === drag.id);
    if (!row) { endDrag(); return; }
    drag.ghost = h("div", { class: "ghost", "aria-hidden": "true", lang: lang(row.name) }, row.name);
    document.body.append(drag.ghost);
    shell.dataset.dragging = "";
  }
  drag.ghost.style.transform = `translate(${e.clientX}px, ${e.clientY}px)`;
  const over = folderAt(e.clientX, e.clientY);
  if (over === drag.over) return;
  drag.over?.removeAttribute("data-over");
  over?.setAttribute("data-over", "");
  drag.over = over;
});
addEventListener("pointerup", () => {
  if (drag.ghost && drag.over) call("moveCompany", drag.id, Number(drag.over.dataset.folder));
  drag.dropped = Boolean(drag.ghost);
  endDrag();
});
addEventListener("pointercancel", endDrag);
addEventListener("blur", endDrag);
// Thả chuột ngay trên dòng cũ thì trình duyệt vẫn coi là một cú bấm
companyList.addEventListener("click", (e) => {
  if (drag.dropped) { e.stopPropagation(); e.preventDefault(); }
  drag.dropped = false;
}, true);

// --- thu gọn cột ---
const side = {
  wanted: true, // người dùng chọn, nhớ qua các lần mở app
  loose: false, // cửa sổ chật mà người dùng vẫn mở cột ra, chỉ nhớ tới khi đổi màn hình
  peeking: false, // chỉ mở ra trong lúc tìm
};
const narrow = matchMedia("(max-width: 70rem)");

// Cửa sổ hẹp mà mở cả trang công ty lẫn ngăn AI thì nhường chỗ cho trang
function isTight() {
  return narrow.matches && chatShown();
}
function placeSide() {
  const open = side.peeking || (isTight() ? side.loose : side.wanted);
  shell.dataset.side = open ? "open" : "rail";
  document.getElementById("side-toggle").setAttribute("aria-expanded", String(open));
}
function moveSide() {
  reframe(placeSide);
}
function toggleSide() {
  side.peeking = false;
  if (isTight()) {
    side.loose = !side.loose;
  } else {
    side.wanted = !side.wanted;
    call("side", side.wanted);
  }
  moveSide();
}
narrow.addEventListener("change", () => { placeSide(); reportSlot(); });

// --- tìm công ty ---
function startFind() {
  if (shell.dataset.side === "rail") {
    side.peeking = true;
    moveSide();
  }
  find.focus();
  find.select();
}
function endFind() {
  find.value = "";
  renderSide();
  if (!side.peeking) return;
  side.peeking = false;
  moveSide();
}

find.addEventListener("focus", () => { if (shell.dataset.side === "rail") startFind(); });
find.addEventListener("input", () => {
  renderSide();
  const count = store.list.rows.filter(matches).length;
  document.getElementById("find-count").textContent = find.value ? t("{n} công ty khớp", { n: count }) : "";
});
find.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && find.value.trim() && !e.isComposing) {
    const first = companyList.querySelector(".company"); // dòng đầu đang hiện, dù nằm trong thư mục
    if (!first) return;
    endFind();
    call("open", Number(first.dataset.id));
  } else if (e.key === "Escape") {
    endFind();
    main.focus();
  } else if (e.key === "ArrowDown") {
    e.preventDefault();
    companyList.querySelector(".company")?.focus();
  }
});
find.addEventListener("blur", (e) => {
  if (side.peeking && !document.getElementById("side").contains(e.relatedTarget)) endFind();
});
// Mũi tên lên xuống đi qua cả thư mục, trái phải thì đóng mở thư mục
companyList.addEventListener("keydown", (e) => {
  const here = document.activeElement;
  if (here.matches(".folder-head") && (e.key === "ArrowLeft" || e.key === "ArrowRight")) {
    const open = here.getAttribute("aria-expanded") === "true";
    if (open === (e.key === "ArrowLeft")) here.click();
    return;
  }
  if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
  e.preventDefault();
  const all = [...companyList.querySelectorAll(".company, .folder-head")];
  const next = all[all.indexOf(here) + (e.key === "ArrowDown" ? 1 : -1)];
  (next || (e.key === "ArrowUp" ? find : null))?.focus();
});

function frameSide() {
  const toggle = document.getElementById("side-toggle");
  toggle.replaceChildren(glyph("side"));
  toggle.title = `${t("Thu gọn hoặc mở cột công ty")} (Ctrl+B)`;
  toggle.ariaLabel = t("Thu gọn hoặc mở cột công ty");
  document.getElementById("side").ariaLabel = t("Công ty và các trang của app");
  companyList.ariaLabel = t("Danh sách công ty");
  find.placeholder = t("Tìm công ty, thư mục");
  find.ariaLabel = `${t("Tìm công ty, thư mục")} (Ctrl+K)`;
}
document.getElementById("side-toggle").addEventListener("click", toggleSide);
document.getElementById("find-box").prepend(glyph("find"));
document.getElementById("find-box").append(h("kbd", { "aria-hidden": "true" }, "Ctrl K"));
