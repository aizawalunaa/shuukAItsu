"use strict";
// Biểu đồ các tuần tới trong Dashboard: mỗi việc cắm một vạch ở đúng ngày giờ của nó.
// Hạn chót là chấm đặc, việc khác là chấm rỗng. Mọi thứ ở đây đều có trong bảng bên dưới.

const DAY_LEAST = 22; // bề ngang tối thiểu của một ngày
const LANES_MOST = 5;
const LABEL_MOST = 150;
const LABEL_LEAST = 40;
const GAP = 8;
const pen = document.createElement("canvas").getContext("2d");
let chartMarks = [];
let chartWidth = 0; // bề ngang của lần vẽ gần nhất

// Số ngày tròn tuần vừa với bề ngang, từ 2 tới 6 tuần
function daysShown(width) {
  return Math.max(14, Math.min(42, Math.floor(Math.floor(width / DAY_LEAST) / 7) * 7));
}

// Chữ nằm bên phải vạch, nên việc sớm hơn ở tầng cao hơn mọi việc mà chữ của nó che
function stack(marks) {
  for (let i = marks.length - 1; i >= 0; i--) {
    const end = marks[i].left + marks[i].width + GAP;
    marks[i].lane = 1 + Math.max(-1, ...marks.slice(i + 1).filter((m) => m.left <= end).map((m) => m.lane));
  }
  return Math.max(0, ...marks.map((m) => m.lane)) + 1;
}

// Xếp tầng để vạch của việc này không cắt qua chữ của việc khác. Quá nhiều tầng thì bỏ bớt chữ:
// việc xa bỏ trước việc gần, hạn chót bỏ sau cùng.
function placeMarks(marks, tile) {
  marks.sort((a, b) => a.left - b.left);
  if (stack(marks) > LANES_MOST) {
    const full = new Map(marks.map((m) => [m, m.width]));
    for (const mark of marks) Object.assign(mark, { named: false, width: tile });
    for (const mark of [...marks].sort((a, b) => b.deadline - a.deadline || a.left - b.left)) {
      Object.assign(mark, { named: true, width: full.get(mark) });
      if (stack(marks) > LANES_MOST) Object.assign(mark, { named: false, width: tile });
    }
    stack(marks);
  }
  for (const mark of marks) mark.lane = Math.min(mark.lane, LANES_MOST - 1); // quá dày, đành chồng lên nhau
  return Math.max(0, ...marks.map((m) => m.lane)) + 1;
}

function chartSection() {
  return h("section", { class: "block", "aria-labelledby": "chart-title" },
    h("div", { class: "block-head" },
      h("h2", { id: "chart-title" }),
      h("ul", { class: "legend" },
        h("li", { "data-deadline": true }, h("i", { "aria-hidden": "true" }), t("Hạn chót")),
        h("li", {}, h("i", { "aria-hidden": "true" }), t("Tuyển chọn, sự kiện")))),
    h("div", { class: "chart", id: "chart" }));
}

function markNode(mark, i) {
  const node = h("button", {
    type: "button", class: "mark", "data-deadline": mark.deadline, "data-near": mark.near, "data-key": `mark-${mark.id}`,
    tabindex: i ? -1 : 0, "aria-label": `${mark.company}: ${sentences(mark.title, mark.about)}`, onclick: () => call("open", mark.at),
  }, h("span", { class: "mark-stem" }),
  h("span", { class: "mark-label" },
    h("span", { class: "mark-tile", lang: lang(mark.initial) }, mark.initial),
    mark.named && h("span", { class: "clip", lang: lang(mark.title) }, mark.title)));
  node.style.setProperty("--x", `${mark.left}px`);
  node.style.setProperty("--lane-at", mark.lane);
  node.style.setProperty("--w", `${mark.width}px`);
  return node;
}

function drawChart(focused) {
  const chart = document.getElementById("chart");
  if (!chart || !store.dashboard) return;
  const width = chart.clientWidth;
  if (!width) return;
  chartWidth = width;
  const { days, marks } = store.dashboard;
  const count = daysShown(width);
  const style = getComputedStyle(chart);
  const tile = parseFloat(style.getPropertyValue("--tile"));
  pen.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
  chartMarks = marks.filter((m) => m.x < count).map((m) => {
    const left = Math.min((m.x / count) * width, width - tile - 2);
    const room = Math.min(LABEL_MOST, width - left - tile - GAP);
    const named = room >= LABEL_LEAST;
    return { ...m, left, named, width: named ? tile + GAP + Math.min(room, Math.ceil(pen.measureText(m.title).width) + 2) : tile };
  });
  chart.style.setProperty("--lanes", Math.max(2, placeMarks(chartMarks, tile)));
  chart.style.setProperty("--days", count);
  document.getElementById("chart-title").textContent = t("{n} tuần tới", { n: count / 7 });
  const key = focused || document.activeElement?.closest(".mark")?.dataset.key;
  chart.replaceChildren(
    h("ol", { class: "chart-days", "aria-hidden": "true" }, days.slice(0, count).map((day, i) =>
      h("li", { "data-weekend": day.weekend, "data-today": i === 0 },
        h("span", { class: "num" }, day.day), h("span", { class: "chart-month" }, day.month)))),
    h("div", { class: "chart-plot", role: "group", "aria-labelledby": "chart-title" },
      chartMarks.length ? chartMarks.map(markNode) : h("p", { class: "quiet" }, t("Chưa có ngày nào trong {n} tuần tới.", { n: count / 7 }))),
    h("div", { class: "chart-card", id: "chart-card", hidden: true }));
  if (key) chart.querySelector(`[data-key="${key}"]`)?.focus({ preventScroll: true });
}

// Vùng giữa đổi cỡ: chỉ vẽ lại khi bề ngang của biểu đồ đổi thật
function fitChart() {
  if (document.getElementById("chart")?.clientWidth !== chartWidth) drawChart();
}

// Chi tiết của việc đang chỉ vào, ngay dưới trục ngày để không che việc khác
function showMark(node) {
  const card = document.getElementById("chart-card");
  if (!card) return;
  const mark = node && chartMarks.find((m) => `mark-${m.id}` === node.dataset.key);
  card.hidden = !mark;
  if (!mark) return;
  card.replaceChildren(
    h("p", { class: "event-title", lang: lang(mark.title) }, mark.title),
    h("p", {}, mark.about),
    h("p", { class: "quiet", lang: lang(mark.company) }, mark.company),
    mark.original ? h("p", { class: "event-original", lang: "ja" }, mark.original) : "",
    mark.doubt ? h("p", { class: "event-doubt" }, mark.doubt) : "");
  const room = card.parentElement.clientWidth - card.offsetWidth;
  card.style.setProperty("--x", `${Math.max(0, Math.min(mark.left, room))}px`);
}

main.addEventListener("pointerover", (e) => showMark(e.target.closest(".mark")));
main.addEventListener("pointerleave", () => showMark(null));
main.addEventListener("focusin", (e) => showMark(e.target.closest(".mark")));
main.addEventListener("focusout", () => showMark(null));
// Tab vào biểu đồ một lần, rồi dùng mũi tên để đi qua từng việc
main.addEventListener("keydown", (e) => {
  const mark = e.target.closest(".mark");
  if (!mark) return;
  if (e.key === "Escape") showMark(null);
  const all = [...main.querySelectorAll(".mark")];
  const next = { ArrowRight: 1, ArrowLeft: -1 }[e.key] && all[all.indexOf(mark) + { ArrowRight: 1, ArrowLeft: -1 }[e.key]];
  if (!next) return;
  e.preventDefault();
  mark.tabIndex = -1;
  next.tabIndex = 0;
  next.focus();
});
