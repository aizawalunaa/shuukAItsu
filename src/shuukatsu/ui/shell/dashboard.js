"use strict";
// Dashboard: mọi sự kiện theo khối, công ty, nhóm. Khối và công ty lọc cả trang, kể cả biểu đồ.

let filterOpen = false;

function companyFilter(filter) {
  const every = filter.groups.flatMap((g) => g.rows.map((r) => r.id));
  return h("div", { class: "picks", id: "company-picks" },
    h("div", { class: "acts" },
      button(t("Chọn tất cả"), () => call("showCompanies", every, true), { key: "pick-all" }),
      button(t("Bỏ chọn tất cả"), () => call("showCompanies", every, false), { key: "pick-none" })),
    filter.groups.map((group) => h("fieldset", {},
      group.name && h("legend", {}, h("label", { class: "check" },
        h("input", {
          type: "checkbox", "data-key": `pick-folder-${group.id}`, checked: group.rows.every((r) => r.on),
          onchange: (e) => call("showCompanies", group.rows.map((r) => r.id), e.target.checked),
        }), h("span", { lang: lang(group.name) }, group.name))),
      h("div", { class: "pick-rows" }, group.rows.map((row) => h("label", { class: "check" },
        h("input", { type: "checkbox", "data-key": `pick-${row.id}`, checked: row.on, onchange: (e) => call("showCompanies", [row.id], e.target.checked) }),
        h("span", { class: "clip", lang: lang(row.name) }, row.name)))))));
}

// Đang lọc thì các công ty được chọn dàn ra hàng ngang, bấm x để bỏ. Chọn hết thì không cần liệt kê
function companyChoice(filter) {
  const every = filter.groups.flatMap((g) => g.rows);
  const chosen = every.filter((r) => r.on);
  return h("div", { class: "company-filter" },
    h("button", {
      type: "button", class: "btn", "aria-expanded": String(filterOpen), "aria-controls": "company-picks", "data-key": "pick",
      onclick: () => { filterOpen = !filterOpen; render(); },
    }, h("span", { class: "chevron", "aria-hidden": "true" }), h("span", {}, filter.label)),
    chosen.length < every.length && chosen.map((row) => h("span", { class: "chosen" },
      h("span", { class: "clip", lang: lang(row.name) }, row.name),
      iconButton("close", t("Bỏ chọn {name}", { name: row.name }), () => call("showCompanies", [row.id], false), { key: `drop-${row.id}` }))),
    filterOpen && companyFilter(filter));
}

function memberRow(row) {
  return h("li", { class: "member", "data-item": `member-${row.id}` },
    h("button", { type: "button", class: "member-open", "data-key": `member-${row.id}`, onclick: () => call("open", row.id) },
      h("span", { class: "tile", "aria-hidden": "true", lang: lang(row.initial) }, row.initial),
      h("span", { class: "member-words" },
        h("span", { class: "member-name clip", lang: lang(row.name) }, row.name),
        row.status && h("span", { class: "clip" }, row.status),
        h("span", { class: "quiet clip" }, row.news && h("strong", {}, row.news), row.line))),
    h("button", {
      type: "button", class: "btn", "data-key": `member-stage-${row.id}`, "data-hint": row.hint, lang: lang(row.stage),
      title: row.hint ? t("AI gợi ý, bấm để xác nhận") : t("Bấm để đổi bước tuyển chọn"),
      onclick: (e) => call("stageMenu", row.id, ...under(e)),
    }, row.stage));
}

function dashboardScreen(state) {
  const d = state.dashboard;
  if (!state.list.rows.length) return firstTime();
  return [
    h("header", { class: "head head-long" },
      h("div", { class: "head-words" }, h("h1", {}, d.title), h("p", { class: "quiet" }, d.about)),
      h("div", { class: "acts" },
        updateButton(0, t("Cập nhật tất cả"), true),
        button(t("Thêm sự kiện"), () => call("addEvent", 0), { icon: "add", key: "add-event" }),
        iconButton("save", t("Xuất các việc đang lọc ra file lịch (.ics)"), () => call("exportCalendar"), { key: "export-calendar" }))),
    h("div", { class: "filters" },
      segments("track", t("Khối"), d.tracks, d.track, (value) => call("track", value))),
    h("div", { id: "progress" }, runSection(state.update)),
    chartSection(),
    h("section", { class: "block", "aria-label": t("Các việc") },
      segments("topic", t("Nhóm"), d.topics.map(([key, label, n]) => [key, n ? `${label} ${n}` : label]), d.topic, (value) => call("topic", value)),
      companyChoice(d.filter),
      d.groups.length ? d.groups.map((group, i) => h("section", { class: "pack", "aria-labelledby": `pack-${i}` },
        h("div", { class: "pack-head" }, h("h3", { id: `pack-${i}` }, group.name), h("span", { class: "num" }, group.rows.length)),
        rows(`pack-${group.name}`, group.rows, eventRow, { class: "events events-wide" })))
        : h("p", { class: "quiet" }, d.nothing)),
    d.companies.length > 0 && h("section", { class: "block", "aria-labelledby": "members-title" },
      h("div", { class: "block-head" }, h("h2", { id: "members-title" }, t("Công ty", { n: 2 })), h("span", { class: "quiet" }, d.reached)),
      rows("members", d.companies, memberRow, { class: "members-list" })),
  ];
}
