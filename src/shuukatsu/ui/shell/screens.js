"use strict";
// Hai màn hình chính: "Sự kiện sắp tới" và chi tiết công ty.

const known = {}; // các dòng đã hiện của từng danh sách, để chỉ dòng mới mới có hiệu ứng

function rows(name, list, make, props) {
  const nodes = list.map(make);
  known[name] = stagger(nodes, known[name]);
  return h("ul", props, nodes);
}

function dateBlock(event) {
  return h("div", { class: "date" },
    h("span", { class: "date-day num" }, event.day),
    h("span", { class: "date-about" }, event.about));
}

function calendarButton(event) {
  return iconButton("calendar", t("Thêm vào Google Calendar"), () => call("calendar", event.id), { key: `cal-${event.id}` });
}

function hideButton(event) {
  return iconButton("hide", t("Ẩn việc này"), () => call("event", event.id, "hidden"), { key: `hide-${event.id}` });
}

// --- việc gấp phải tự làm ---
function needRow(item, withCompany) {
  const event = item.event;
  const lead = event ? dateBlock(event)
    : h("div", { class: "date" }, glyph(item.kind === "login" ? "key" : "warning"));
  const company = h("button", {
    type: "button", class: "link", lang: lang(item.company), "data-key": `need-open-${item.key}`,
    onclick: () => call("open", item.id),
  }, item.company);
  const acts = [];
  if (event) {
    acts.push(button(t("Đã xong"), () => call("event", event.id, "done"), { icon: "check", key: `done-${event.id}` }));
    if (item.kind === "late") {
      acts.push(button(t("Bỏ qua"), () => call("event", event.id, "hidden"), { key: `hide-${event.id}` }));
    } else if (!withCompany) {
      acts.push(calendarButton(event), hideButton(event));
    }
  } else {
    if (item.canEdit) acts.push(button(t("Sửa ID, mật khẩu"), () => call("edit", item.id), { key: `edit-${item.id}` }));
    acts.push(button(t("Mở mypage"), () => call("mypage", item.id), { key: `go-${item.id}` }));
  }
  return h("li", { class: "need", "data-kind": item.kind, "data-item": item.key },
    lead,
    h("div", { class: "need-words" },
      h("p", { class: "need-title", lang: lang(item.title) }, item.title),
      !withCompany && event?.original && h("p", { class: "event-original clip", lang: "ja", title: event.original }, event.original),
      event?.doubt && h("p", { class: "event-doubt" }, event.doubt),
      h("p", { class: "need-text" }, withCompany && company, h("span", {}, item.text))),
    h("div", { class: "acts" }, acts));
}

function runRow(row) {
  return h("li", { class: "step", "data-state": row.state, "data-item": `run-${row.id}-${row.state}` },
    h("button", { type: "button", class: "step-open", "data-key": `run-${row.id}`, onclick: () => call("open", row.id) },
      h("span", { class: "clip", lang: lang(row.company) }, row.company),
      h("span", { class: "step-text clip", title: row.text }, row.text)),
    h("span", { class: "sheen", "aria-hidden": "true" }));
}

const ORDER = ["opening", "reading", "asking", "attention", "done", "waiting"];

// Xong rồi thì chỉ còn một câu: việc cần bạn có khối riêng, tin mới có chấm ở cột công ty
function lastRun(run) {
  if (run.running || !run.rows.length) return "";
  const quiet = run.rows.filter((r) => r.quiet).length;
  const all = t("Vừa cập nhật {n} công ty.", { n: run.rows.length });
  return quiet ? `${all} ${t("{n} công ty không có gì mới.", { n: quiet })}` : all;
}

function sortedRun(run) {
  return [...run.rows].sort((a, b) => a.quiet - b.quiet || ORDER.indexOf(a.state) - ORDER.indexOf(b.state));
}

function runSection(run) {
  if (!run.running) return null;
  return h("section", { class: "block", "aria-labelledby": "run-title" },
    h("div", { class: "block-head" }, h("h2", { id: "run-title" }, t("Đang cập nhật"))),
    rows("run", sortedRun(run), runRow, { class: "steps" }));
}

// Nút cập nhật và mũi tên để chỉ cập nhật một khối. id 0 là mọi công ty
function updateButton(id, label, main) {
  const disabled = store.update.running;
  return h("div", { class: "duo" },
    button(label, () => call("update", id, ""), { icon: "refresh", main, key: "update", disabled }),
    h("button", {
      type: "button", class: main ? "btn btn-main" : "btn", "aria-haspopup": "menu", disabled, "data-key": "update-more",
      "aria-label": t("Chỉ cập nhật một khối"), title: t("Chỉ cập nhật một khối"), onclick: (e) => call("updateMenu", id, ...under(e)),
    }, glyph("down")));
}

// --- sự kiện sắp tới ---
function homeScreen(state) {
  if (!state.list.rows.length) return firstTime(state.home.setup);
  const { urgent, soon, later, more } = state.home;
  const about = [
    urgent.length ? t("{n} việc gấp cần bạn tự làm.", { n: urgent.length }) : t("Không có việc nào gấp."),
    lastRun(state.update),
  ];
  const block = (id, title, body, extra) => h("section", { class: "block", "aria-labelledby": id },
    h("div", { class: "block-head" }, h("h2", { id }, title), extra), body);
  return [
    h("header", { class: "head" },
      h("div", { class: "head-words" },
        h("h1", {}, t("Sự kiện sắp tới")),
        h("p", { class: "quiet" }, about.filter(Boolean).join(" ")))),
    state.home.setup && prefBlock("setup-title", t("Chuẩn bị app"), setupRows(state.home.setup),
      h("div", { class: "acts" }, button(t("Xong, ẩn phần này"), () => call("setupDone"), { icon: "check", key: "setup-done" }))),
    urgent.length > 0 && rows("yours", urgent, (item) => needRow(item, true), { class: "needs", "aria-label": t("Việc gấp") }),
    h("div", { id: "progress" }, runSection(state.update)),
    block("soon-title", t("7 ngày tới"), soon.length ? rows("soon", soon, eventRow, { class: "events" })
      : h("p", { class: "quiet" }, urgent.some((item) => item.event) ? t("Ngoài các việc gấp ở trên thì không còn gì.") : t("Không có gì trong 7 ngày tới."))),
    later.length > 0 && block("later-title", t("Sau đó"), rows("later", later, eventRow, { class: "events" }),
      button(more ? t("Xem thêm {n} việc ở Dashboard", { n: more }) : t("Xem lịch ở Dashboard"), () => call("go", "dashboard"), { key: "to-dashboard" })),
  ];
}

// Ở máy mới: ba bước, làm theo thứ tự nào cũng được
function setupRows({ companies, missing, problem, ai, note, testing }) {
  const names = missing.map((one) => button(one.name, () => call("edit", one.id), { icon: "key", key: `password-${one.id}` }));
  const passwords = problem ? t("Không đọc được Credential Manager ({error}).", { error: problem })
    : missing.length ? t("Còn {n} công ty chưa có mật khẩu trên máy này. Bấm vào tên để nhập.", { n: missing.length })
      : companies ? t("Mọi công ty đã có mật khẩu.") : "";
  return [
    prefRow(t("1. Danh sách công ty"),
      companies ? t("Đã có {n} công ty.", { n: companies })
        : t("Thêm từng công ty đã có tài khoản mypage, lấy cả danh sách từ file Excel, hoặc mở file Sao lưu mang từ máy cũ sang."),
      button(t("Thêm công ty"), () => call("add"), { icon: "add", main: !companies, key: "first-add" }),
      button(t("Import từ Excel"), () => call("importExcel"), { icon: "import", key: "first-import" }),
      button(t("Lấy từ máy cũ"), () => call("restoreCopy"), { key: "first-restore" })),
    prefRow(t("2. Mật khẩu của từng công ty"),
      `${t("Chỉ nằm trong Windows Credential Manager của máy này, nên máy mới phải nhập lại. Cột mật khẩu trong Excel được cất vào đó khi import.")} ${passwords}`,
      names),
    prefRow("3. AI",
      `${t("Để tóm tắt trang và thư. Cần cài và đăng nhập sẵn {name} trên máy này, đổi được ở Cài đặt.", { name: ai })} ${t("Gửi một câu cố định, không kèm dữ liệu nào của bạn.")}`,
      note.text && h("p", { class: "pref-note text", role: "status", "data-tone": note.tone }, note.text),
      button(t("Thử AI"), () => call("testAi"), { key: "setup-ai", disabled: testing }),
      button(t("Cài đặt"), () => call("go", "settings"), { icon: "settings", key: "setup-settings" })),
  ];
}

function firstTime(setup) {
  return [
    h("header", { class: "head" }, h("div", { class: "head-words" },
      h("h1", {}, t("Chưa có công ty nào")), h("p", { class: "quiet" }, t("Ba bước để dùng app trên máy này.")))),
    setup && h("div", { class: "prefs" }, setupRows(setup)),
  ];
}

// --- chi tiết công ty ---
function eventRow(event) {
  const acts = event.done
    ? [iconButton("undo", t("Chuyển lại thành chưa xong"), () => call("event", event.id, "open"), { key: `open-${event.id}` })]
    : [
      !event.past && calendarButton(event),
      event.sortable && iconButton("tag", t("Đổi khối hoặc nhóm"), (e) => call("labelMenu", event.id, ...under(e)), { key: `tag-${event.id}` }),
      iconButton("check", t("Đánh dấu đã xong"), () => call("event", event.id, "done"), { key: `done-${event.id}` }),
      hideButton(event),
    ];
  return h("li", { class: "event", "data-near": event.near, "data-done": event.done, "data-past": event.past, "data-item": `event-${event.id}` },
    dateBlock(event),
    h("div", { class: "event-words" },
      h("p", { class: "event-title", lang: lang(event.title) }, event.title),
      event.original && h("p", { class: "event-original clip", lang: "ja", title: event.original }, event.original),
      event.doubt && h("p", { class: "event-doubt" }, event.doubt),
      h("p", { class: "event-about" },
        event.company && h("button", {
          type: "button", class: "link", lang: lang(event.company), "data-key": `at-${event.id}`, onclick: () => call("open", event.at),
        }, event.company),
        h("span", {}, event.left),
        h("span", {}, listed(event.label, event.track))),
      event.moved && h("div", { class: "asks" },
        h("span", {}, t("Dời từ {day} sang ngày này?", { day: event.moved })),
        button(t("Đúng"), () => call("moved", event.id, true), { key: `moved-${event.id}`, title: t("Ẩn ngày cũ") }),
        button(t("Không"), () => call("moved", event.id, false), { key: `kept-${event.id}`, title: t("Giữ cả hai việc") }))),
    h("div", { class: "acts acts-tight" }, acts));
}

function stagePath(company) {
  const { steps, hint, hintKey, closed, key } = company.stage;
  return h("section", { class: "stage", "aria-label": t("Bước tuyển chọn") },
    h("ol", { class: "path", "data-closed": closed },
      steps.map((step) => h("li", { "data-state": step.state },
        h("button", {
          type: "button", "data-key": `stage-${step.key}`, title: t("Bấm để chọn bước này"),
          "aria-current": step.state === "now" ? "step" : undefined,
          onclick: () => step.key !== key && call("stage", company.id, step.key),
        }, h("i", { "aria-hidden": "true" }), h("span", { lang: lang(step.label) }, step.label))))),
    h("button", {
      type: "button", class: "btn stage-stop", "aria-pressed": String(closed), "data-key": "stage-closed",
      onclick: () => call("stage", company.id, closed ? "entry" : "closed"),
    }, closed ? t("Đã dừng") : t("Đánh dấu đã dừng")),
    hint && h("div", { class: "asks" },
      h("span", {}, t("AI đọc trang và nghĩ bạn đang ở bước {stage}. Đúng không?", { stage: hint })),
      button(t("Đúng"), () => call("stage", company.id, hintKey), { key: "hint-yes" }),
      button(t("Không phải"), () => call("rejectStage", company.id), { key: "hint-no" })));
}

const picked = {}; // công ty: bản tóm tắt đang xem

function summarySection(company) {
  const all = company.summaries;
  const item = all.find((s) => s.id === picked[company.id]) || all[0];
  const choose = all.length > 1 && h("select", {
    class: "select", "aria-label": t("Chọn bản tóm tắt"), "data-key": "summary-pick",
    onchange: (e) => { picked[company.id] = Number(e.target.value); render(); },
  }, all.map((s) => h("option", { value: s.id, selected: s === item }, s.when)));
  return h("section", { class: "summary", "aria-labelledby": "summary-title" },
    h("div", { class: "block-head" }, h("h2", { id: "summary-title" }, t("Tóm tắt")),
      choose || (item && h("span", { class: "quiet" }, item.when))),
    company.busy ? skeleton(company.busy)
      : item ? h("div", { class: "prose text" }, reveal(`summary-${company.id}`, item.id, markdown(item.text)))
        : h("p", { class: "quiet" }, t("Chưa có bản tóm tắt. Mở mypage rồi bấm Tóm tắt trang này, hoặc bấm Cập nhật.")));
}

// Bản tóm tắt mới tới lúc đang xem thì hiện dần theo đoạn. Mở lại bản cũ thì hiện ngay.
const shownText = {};
function reveal(slot, id, blocks) {
  if (shownText[slot] !== undefined && id > shownText[slot]) {
    blocks.forEach((block, i) => {
      block.classList.add("arrive");
      block.style.setProperty("--i", Math.min(i, MAX_STEPS * 2));
    });
  }
  shownText[slot] = id;
  return blocks;
}

function skeleton(label) {
  return h("div", { class: "bones", role: "status" },
    h("p", { class: "quiet" }, `${label}...`),
    ["long", "mid", "long", "short"].map((size) => h("div", { class: "bone", "data-size": size, "aria-hidden": "true" })));
}

function companyScreen(state) {
  const company = state.company;
  const about = [company.status, company.note].filter(Boolean);
  const open = !company.host
    ? button(t("Thêm URL"), () => call("edit", company.id), { icon: "add", main: true, key: "open" })
    : button(company.registering ? t("Tiếp tục đăng ký") : t("Mở mypage"), () => call("mypage", company.id), { icon: "external", main: true, key: "open" });
  const urgent = new Set(company.attention.map((item) => item.event?.id));
  const events = company.events.filter((e) => e.moved || !urgent.has(e.id)); // hạn gấp đã nằm ở khối trên
  const nothing = company.events.length || company.done.length ? t("Không còn ngày nào khác.")
    : t("Chưa có ngày nào. App tự thêm sau mỗi lần tóm tắt, hoặc bạn bấm dấu cộng để ghi tay.");
  return [
    h("header", { class: "head head-long" },
      h("div", { class: "head-words" },
        h("h1", { class: "text", lang: lang(company.name) }, company.name),
        h("p", { class: "quiet" }, about.length ? about.join(". ") : company.host || t("Chưa có URL mypage."))),
      h("div", { class: "acts" }, open,
        company.host && !company.registering && updateButton(company.id, t("Cập nhật công ty này")),
        iconButton("more", t("Sửa, xóa, yêu thích, chuyển thư mục"), (e) => menuAt(e, company.id), { key: "more" }))),
    company.attention.length > 0 && h("section", { "aria-labelledby": "yours-title" },
      h("h2", { class: "unseen", id: "yours-title" }, t("Việc gấp")),
      rows(`yours-${company.id}`, company.attention, (item) => needRow(item, false), { class: "needs" })),
    !company.registering && stagePath(company),
    h("div", { class: "columns" },
      h("div", { class: "column" },
        h("section", { class: "block", "aria-labelledby": "dates-title" },
          h("div", { class: "block-head" },
            h("h2", { id: "dates-title" }, t("Ngày cần nhớ")),
            iconButton("add", t("Thêm sự kiện"), () => call("addEvent", company.id), { key: "add-event" })),
          events.length ? rows(`dates-${company.id}`, events, eventRow, { class: "events" }) : h("p", { class: "quiet" }, nothing),
          company.done.length > 0 && h("details", { class: "more" },
            h("summary", { "data-key": "done-list" }, t("{n} việc đã xong", { n: company.done.length })),
            h("ul", { class: "events" }, company.done.map(eventRow))),
          company.away && h("p", { class: "quiet" }, company.away))),
      summarySection(company)),
  ];
}
