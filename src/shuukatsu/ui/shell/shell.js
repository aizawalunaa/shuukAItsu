"use strict";
// Nối vỏ với Python: nhận dữ liệu, vẽ lại vùng cần vẽ, chuyển màn hình.

const store = { page: { name: "home", id: null }, list: { folders: [], rows: [], selected: null }, home: { urgent: [], soon: [], later: [], more: 0 }, update: { rows: [] }, web: null, company: null, settings: null, dashboard: null, answers: null, person: null, personNotes: null, register: null, panel: { open: false, width: 360, side: 264 }, chat: { messages: [], suggestions: [], sessions: [] } };
const root = document.documentElement;
const shell = document.getElementById("shell");
const main = document.getElementById("main");
let bridge = null;
let shown = null; // màn hình đang nằm trong DOM, chậm hơn store.page một nhịp lúc chuyển cảnh
let moving = 0;
let behind = false; // có dữ liệu mới tới giữa lúc chuyển cảnh, chuyển xong mới vẽ
let warmed = false; // đã vẽ thử các hình nặng, xem warmUp
let drawnRunning = false; // lúc vẽ màn hình này thì có đang cập nhật không

function call(name, ...args) {
  bridge?.call(name, JSON.stringify(args));
}

// --- chuyển cảnh ---
// Trình duyệt chờ một khung hình rồi mới gọi apply. Khung hình không tới thì nó chờ 4 giây, và người
// dùng thấy trang trống. Nên lần vẽ đầu không có hiệu ứng, lần sau trễ quá thì bỏ hiệu ứng.
const LATE_MS = 300;
const calm = matchMedia("(prefers-reduced-motion: reduce)");
async function change(kind, apply, begin) {
  const nothingYet = !main.childElementCount;
  if (nothingYet || root.dataset.motion === "off" || calm.matches || document.hidden || !document.startViewTransition) {
    apply();
    return;
  }
  moving++;
  endGlide();
  root.dataset.move = kind;
  let late = 0;
  const move = document.startViewTransition(() => {
    clearTimeout(late);
    apply();
  });
  late = setTimeout(() => move.skipTransition(), LATE_MS);
  move.ready.then(begin, () => {}); // bấm nhanh thì lần sau cắt ngang lần trước
  await move.finished.catch(() => {});
  moving--;
  if (!moving) endGlide();
  if (!moving && behind) render();
}

// --- thu, mở cột công ty và ngăn AI ---
// Vùng giữa đổi bề ngang nên chữ xuống dòng khác đi. Dàn trang lại từng khung hình thì giật, nên dàn một
// lần rồi trượt ảnh chụp: mép vùng đi theo cột, nội dung đi đúng quãng của nó, chỗ khác nhau thì hòa mờ.
function places() {
  const left = (node) => node.getBoundingClientRect().left;
  return { edge: left(main), inner: left(main.querySelector(".page > *") || main), chat: chatBox.offsetWidth };
}
function reframe(apply) {
  let from, to;
  change("frame", () => {
    from = places();
    apply();
    if (shown === "dashboard") fitChart(); // ngay bây giờ, không để tới giữa lúc trượt
    to = places();
  }, () => glide(from, to)).then(() => reportSlot());
}
// Hiệu ứng gắn vào ảnh chụp theo tên, nên không gỡ thì lần chuyển cảnh sau vẫn còn dính
let glides = [];
function endGlide() {
  glides.forEach((one) => one.cancel());
  glides = [];
}
function glide(from, to) {
  const token = (name) => getComputedStyle(root).getPropertyValue(name).trim();
  const time = parseFloat(token("--dur-side"));
  const play = (part, frames, ease = "--ease-move", duration = time) =>
    glides.push(root.animate(frames, { pseudoElement: `::view-transition-${part}`, duration, easing: token(ease), fill: "both" }));
  const slide = (start, end) => ({ translate: [`${start}px`, `${end}px`] });
  const edge = from.edge - to.edge;
  const inner = from.inner - to.inner - edge; // phần nội dung đi khác với mép
  if (edge) {
    play("group(main)", slide(edge, 0));
    play("group(bar)", slide(edge, 0));
    play("old(side)", { opacity: [1, 0] }, "--ease-exit");
    play("new(side)", { opacity: [0, 1] }, "--ease-enter");
  }
  play("old(main)", slide(0, -inner));
  play("new(main)", slide(inner, 0));
  const blend = parseFloat(token("--dur-short"));
  play("new(main)", { opacity: [0, 1] }, "--ease-move", blend);
  if (!edge) play("old(main)", { opacity: [1, 0] }, "--ease-move", blend); // có trượt mép thì nó phải che cột bên dưới
  if (!from.chat && to.chat) play("new(chat)", slide(to.chat, 0));
  if (from.chat && !to.chat) play("old(chat)", slide(0, from.chat));
  reportSlot(time);
}

// --- vẽ ---
// Vẽ lại từ đầu mỗi khi có dữ liệu mới
const SCREENS = { home: homeScreen, company: companyScreen, settings: settingsScreen, dashboard: dashboardScreen };
// Dựng khung một lần rồi chỉ thay phần đổi: trang thật nằm đè lên, hoặc người dùng đang gõ trong đó
const FRAMES = {
  web: [webScreen, paintWeb],
  answers: [answersScreen, paintAnswers],
  person: [personScreen, paintPerson],
  register: [registerScreen, paintRegister],
};
function render() {
  const { name } = store.page;
  if (!store[name] && name !== "web") return; // mypage có khung chờ trước khi có dữ liệu
  behind = false;
  if (FRAMES[name]) {
    const [frame, update] = FRAMES[name];
    if (shown !== name) paint(main, frame(store));
    update(store);
  } else {
    const mark = document.activeElement?.closest(".mark")?.dataset.key;
    const page = h("div", { class: "page" }, SCREENS[name](store));
    if (shown !== name || !keepProgress(page)) paint(main, page);
    if (name === "dashboard") drawChart(mark);
  }
  shown = name;
  if (!warmed) requestIdleCallback(warmUp);
  warmed = true;
  drawnRunning = store.update.running;
}

// Đang cập nhật mà màn hình có dữ liệu mới: thay mọi khối trừ khối tiến độ
function keepProgress(page) {
  const box = document.getElementById("progress");
  if (typing.on || !box?.querySelector(".steps") || !page.querySelector(".steps")) return false;
  patch(box.parentNode, [...page.children].map((node) => (node.id === "progress" ? box : node)));
  renderProgress();
  return true;
}

// Lần đầu vẽ nút hai nửa (bo góc một bên) và ô chọn, GPU phải biên dịch shader và khựng 30-60 ms, đúng
// lúc đang chuyển cảnh. Nên vẽ thử chúng ngoài mép cửa sổ khi app vừa mở và đang rảnh.
const WARM_MS = 1000;
function warmUp() {
  const duo = (name) => h("div", { class: "duo" }, h("span", { class: name }, "a"), h("span", { class: name }, "a"));
  const box = h("div", { class: "warm", "aria-hidden": "true", inert: true },
    duo("btn btn-main"), duo("btn"), h("select", { class: "select" }, h("option", {}, "a")));
  document.body.append(box);
  setTimeout(() => box.remove(), WARM_MS);
}

// Phần tiến độ trong màn hình đang mở. Chỉ thay dòng vừa đổi, để vệt sáng của dòng khác chạy tiếp
function renderProgress() {
  const box = document.getElementById("progress");
  const list = box?.querySelector(".steps");
  if (!list) return;
  const old = new Map([...list.children].map((node) => [node.dataset.item, node]));
  const nodes = sortedRun(store.update).map((row) => {
    const fresh = runRow(row);
    const kept = old.get(fresh.dataset.item);
    return kept && kept.textContent === fresh.textContent ? kept : fresh;
  });
  known.run = stagger(nodes, known.run);
  patch(list, nodes);
}

function renderRun() {
  const run = store.update;
  const box = document.getElementById("run");
  if (run.running) {
    paint(box, h("p", { class: "quiet clip", role: "status" }, run.status),
      button(t("Dừng"), () => call("stopUpdate"), { icon: "stop", key: "stop-update" }));
  } else {
    paint(box);
  }
  meter("update", run.running ? run.done / Math.max(1, run.total) : 0, run.running);
}

function renderScreen(name) {
  if (shown !== name || store.page.name !== name) return;
  if (moving) behind = true;
  else render();
}

function repaint() {
  renderSide();
  renderRun();
  render();
  renderChat();
}

// Một thanh tiến độ mảnh dưới thanh trên cùng: đang cập nhật thì ưu tiên, không thì là trang đang tải
const meters = { update: 0, web: 0 };
let updating = false;
function meter(name, value, running) {
  if (name === "update") updating = running;
  meters[name] = value;
  const bar = document.getElementById("meter");
  const now = updating ? Math.max(0.02, meters.update) : meters.web;
  bar.hidden = !now;
  bar.firstElementChild.style.transform = `scaleX(${now})`;
}

// --- ô trống cho trang thật ---
// time: trang mypage trượt tới chỗ mới trong chừng này ms, cùng nhịp với vỏ. 0 là tới ngay
function reportSlot(time = 0) {
  const slot = document.getElementById("slot");
  if (!slot || (moving && !time)) return;
  const box = slot.getBoundingClientRect();
  call("slot", Math.round(box.left), Math.round(box.top), Math.round(box.width), Math.round(box.height), time);
}
const watcher = new ResizeObserver(() => requestAnimationFrame(() => reportSlot()));
new ResizeObserver(() => shown === "dashboard" && fitChart()).observe(main);

function watchSlot() {
  watcher.disconnect();
  const slot = document.getElementById("slot");
  if (slot) watcher.observe(slot);
  reportSlot();
}

// --- thông báo ngắn ---
const TOAST_MS = 6000;
let toastTimer = 0;
function toast({ text, undo, label, stay }) {
  const box = document.getElementById("toast");
  const hide = () => { box.hidden = true; };
  const wait = () => { clearTimeout(toastTimer); if (!stay) toastTimer = setTimeout(hide, TOAST_MS); };
  box.hidden = false;
  paint(box, h("p", { class: "clip", title: text }, text),
    undo && button(label || t("Hoàn tác"), () => { hide(); call("undo"); }, { key: "undo" }),
    iconButton("close", t("Đóng thông báo"), hide, { key: "toast-close" }));
  box.onpointerenter = box.onfocusin = () => clearTimeout(toastTimer);
  box.onpointerleave = box.onfocusout = wait;
  wait();
}

// --- dữ liệu từ Python ---
const RECEIVE = {
  words({ language, all }) {
    Object.assign(words, { language, all });
    root.lang = language;
    frameSide();
    placeSideWidth();
    if (shown) repaint(); // lần đầu thì các mảnh khác sắp tới
  },
  look({ mode, motion }) {
    root.dataset.mode = mode;
    root.dataset.motion = motion;
  },
  side(open) {
    side.wanted = open;
    placeSide();
  },
  list() {
    renderSide();
    if (!shown || chatToggle.hidden !== canChat()) return; // chỉ khi vừa có công ty đầu tiên, hoặc hết công ty
    placeSide();
    renderChat();
  },
  home() {
    renderSide();
    renderScreen("home");
  },
  update() {
    renderRun();
    // Cả màn hình chỉ vẽ lại lúc bắt đầu, lúc xong. Ở giữa thì chỉ thay phần tiến độ
    if (drawnRunning !== store.update.running) ["home", "dashboard", "company"].forEach(renderScreen);
    else if (moving) behind = true;
    else renderProgress();
  },
  company: () => renderScreen("company"),
  settings: () => renderScreen("settings"),
  dashboard: () => renderScreen("dashboard"),
  answers: () => renderScreen("answers"),
  personNotes: () => renderScreen("person"),
  register: () => renderScreen("register"),
  page() {
    side.peeking = side.loose = false;
    Object.assign(panel, { max: false, list: false, renaming: 0, filter: "" });
    find.value = "";
    for (const name of Object.keys(known)) delete known[name]; // cả màn hình đã có hiệu ứng riêng
    meter("web", 0);
    change("page", () => {
      shown = null;
      // Đọc và đặt chỗ cuộn trước, khi trang còn sạch: đã sửa DOM rồi mới đọc là phải dàn trang thêm
      main.scrollTop = 0;
      renderSide();
      shell.dataset.page = store.page.name;
      placeSide();
      placeChat(); // trước khi vẽ, để biểu đồ biết đúng bề ngang và chỉ vẽ một lần
      render();
      renderChat();
    }).then(watchSlot);
  },
  web() {
    if (shown !== "web" || store.page.name !== "web" || !store.web) return;
    paintWeb(store);
  },
  panel() {
    placeSideWidth();
    if (!shown) return;
    const apply = () => {
      placeSide();
      renderChat();
      if (chatShown() && document.activeElement === chatToggle) document.getElementById("ask")?.focus();
    };
    if (chatBox.hidden === chatShown()) return reframe(apply);
    apply();
    reportSlot();
  },
  chat() { if (shown && chatShown()) renderChat(); },
  toast,
  folderForm,
  eventForm,
  consentForm,
  crashForm,
  logForm,
  reportForm,
  key(what) {
    if (what === "search") startFind();
    else toggleSide();
  },
};

new QWebChannel(qt.webChannelTransport, (channel) => {
  bridge = channel.objects.bridge;
  bridge.pushed.connect((name, raw) => {
    const data = JSON.parse(raw);
    if (name in store) store[name] = data;
    RECEIVE[name]?.(data);
  });
  call("ready");
});
