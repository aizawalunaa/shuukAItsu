"""Dữ liệu của Dashboard, Kho ES, Hồ sơ, Đăng ký mới trong vỏ HTML.

Cùng luật với snapshot.py: không login ID, không mật khẩu, không URL. Nội dung Kho ES và Hồ sơ là
chữ người dùng tự gõ trong app, chỉ gửi sang vỏ khi đúng trang đó đang mở.
"""

import re
from collections import Counter
from datetime import datetime, timedelta

from .. import person, scan
from ..i18n import listed, long_day, moment, month, short_day, t
from ..labels import TOPICS, TRACKS
from ..redact import HIDDEN
from ..store import EVENT_KINDS, STAGES, Account, Event, Store
from ..view import View
from .answer_help import AnswerHelp
from .answers import COMMON, count_chars
from .answers import TOPICS as QUESTIONS
from .company_list import countdown
from .dashboard import STAGE_ORDER, due_soon, group_events, group_topics
from .drafts import AnswerDraft
from .snapshot import event_row, folders
from .theme import initial

CHART_DAYS = 42  # biểu đồ tự lấy bớt cho vừa bề ngang


# --- Dashboard ---
def dashboard(store: Store, topic: str, now: datetime) -> dict:
    view, accounts = View.load(store), {a.id: a for a in store.accounts()}
    everything = store.events()
    events = [e for e in everything if view.shows(e)]
    shown = [e for e in events if not topic or e.topic == topic]
    waiting = Counter(e.topic for e in events if e.status == "open" and e.when() >= now)
    by_id = {e.id: e for e in events if e.status == "open"}
    soon = due_soon(events, now)
    said = t("{n} việc trong 7 ngày tới.", n=soon) if soon else t("Không có gì trong 7 ngày tới.")
    if everything:
        nothing = t("Không có việc nào khớp với khối, công ty và nhóm đang chọn.")
    else:
        nothing = t(
            "Chưa có sự kiện nào. Bấm Cập nhật, hoặc mở một công ty rồi bấm Tóm tắt, "
            "app sẽ đưa hạn chót và ngày hẹn trên trang vào đây."
        )
    return {
        "title": long_day(now),
        "about": " ".join([said, *_hidden_text(view, everything, now)]),
        "track": view.track,
        "tracks": [*((k, t(v)) for k, v in TRACKS.items()), ("", t("Cả hai"))],
        "filter": _company_filter(store, view),
        "topic": topic,
        "topics": [("", t("Tất cả"), 0), *((k, t(v), waiting[k]) for k, v in TOPICS.items())],
        "days": _chart_days(now),
        "marks": _marks(shown, accounts, now),
        "groups": [
            {
                "name": t(name),
                "rows": [
                    event_row(e, now, by_id.get(e.moved_from) if e.status == "open" else None)
                    | {"company": accounts[e.account_id].name, "at": e.account_id, "sortable": True}
                    for e in items
                ],
            }
            for name, items in (group_events if topic else group_topics)(shown, now)
        ],
        "nothing": nothing,
        **_companies(store, view, events, now),
    }


def _hidden_text(view: View, events: list[Event], now: datetime) -> list[str]:
    """Nhắc còn việc nằm ngoài bộ lọc, để không sót hạn chót vì quên đang lọc."""
    ahead = [e for e in events if e.status == "open" and e.when() >= now]
    track = sum(not view.in_track(e) for e in ahead)
    company = sum(view.in_track(e) and not view.shows(e) for e in ahead)
    found = []
    if track:
        other = t(TRACKS["ri" if view.track == "bun" else "bun"])
        found.append(t("Đang ẩn {n} việc của {track}.", n=track, track=other))
    if company:
        found.append(t("Đang ẩn {n} việc của công ty bỏ chọn.", n=company))
    return found


def _company_filter(store: Store, view: View) -> dict:
    accounts = store.accounts()
    shown = sum(a.id not in view.hidden for a in accounts)
    groups = [*((f["id"], f["name"]) for f in folders(store)), (0, "")]
    return {
        "label": (
            t("{shown}/{n} công ty", shown=shown, n=len(accounts))
            if shown < len(accounts)
            else t("Mọi công ty")
        ),
        "groups": [
            {"id": folder_id, "name": name, "rows": rows}
            for folder_id, name in groups
            if (
                rows := [
                    {"id": a.id, "name": a.name, "on": a.id not in view.hidden}
                    for a in accounts
                    if (a.folder_id or 0) == folder_id
                ]
            )
        ],
    }


def _chart_days(now: datetime) -> list[dict]:
    days = [now + timedelta(days=i) for i in range(CHART_DAYS)]
    # Tên tháng ở đầu biểu đồ và ở ngày 1, bỏ ở đầu nếu ngày 1 quá gần
    near_next = (now + timedelta(days=3)).month != now.month
    return [
        {
            "day": day.day,
            "weekend": day.weekday() >= 5,
            "month": month(day) if day.day == 1 or (i == 0 and not near_next) else "",
        }
        for i, day in enumerate(days)
    ]


def _marks(events: list[Event], accounts: dict[int, Account], now: datetime) -> list[dict]:
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    marks = []
    for event in events:
        when = event.when()
        if event.status != "open" or not now <= when < start + timedelta(days=CHART_DAYS):
            continue
        row, name = event_row(event, now), accounts[event.account_id].name
        day = f"{short_day(when)} {event.time}".strip()
        about = listed(t(EVENT_KINDS[event.kind]), day, countdown(event, now))
        marks.append(
            {
                "id": event.id,
                "at": event.account_id,
                "x": round((when - start) / timedelta(days=1), 3),
                "deadline": event.kind == "deadline",
                "near": row["near"],
                "title": event.title,
                "original": row["original"],
                "doubt": row["doubt"],
                "company": name,
                "initial": initial(name),
                "about": about,
            }
        )
    return marks


def _companies(store: Store, view: View, events: list[Event], now: datetime) -> dict:
    accounts = [a for a in store.accounts() if a.id not in view.hidden]
    stages, news = store.stages(), store.unread_news()
    summarized = store.last_summaries()
    reached = Counter(stages[a.id] for a in accounts if stages[a.id])
    upcoming: dict[int, Event] = {}
    for event in events:
        if event.status == "open" and event.when() >= now:
            upcoming.setdefault(event.account_id, event)
    rows = []
    for account in sorted(accounts, key=lambda a: STAGE_ORDER.index(stages[a.id])):
        stage, coming = stages[account.id], upcoming.get(account.id)
        hint = account.stage_hint if account.stage_hint != stage else ""
        if coming:
            line = f"{countdown(coming, now)}: {coming.title}"
        elif when := summarized.get(account.id):
            line = t("Tóm tắt {when}", when=moment(when))
        else:
            line = t("Chưa tóm tắt") if account.url else t("Chưa có URL")
        fresh = len(news.get(account.id, []))
        rows.append(
            {
                "id": account.id,
                "name": account.name,
                "initial": initial(account.name),
                "status": view.status(account),
                "news": t("{n} dòng mới", n=fresh) if fresh else "",
                "line": line[0].upper() + line[1:],
                "stage": f"{t(STAGES[hint])}?" if hint else t(STAGES[stage]),
                "hint": bool(hint),
            }
        )
    return {
        "companies": rows,
        "reached": listed(*(f"{t(v)} {reached[k]}" for k, v in STAGES.items() if reached[k])),
    }


# --- Kho ES ---
def answers(store: Store, draft: AnswerDraft, helper: AnswerHelp) -> dict:
    accounts = store.accounts()
    names = {a.id: a.name for a in accounts}
    rows = []
    for answer in store.answers():
        used, limit = count_chars(answer.text), answer.char_limit
        rows.append(
            {
                "id": answer.id,
                "company": names.get(answer.account_id, t(COMMON)),
                "topic": answer.topic,
                "text": answer.text,
                "count": f"{used}/{limit}" if limit else str(used),
                "over": bool(limit and used > limit),
                "day": short_day(datetime.strptime(answer.updated_at[:10], "%Y-%m-%d")),
            }
        )
    return {
        "rows": rows,
        "accounts": [(0, t(COMMON)), *((a.id, a.name) for a in accounts)],
        "questions": QUESTIONS,
        "editor": draft.snapshot(),
        "help": helper.snapshot(),
        "hidden": HIDDEN,  # chữ app che trước khi gửi AI
    }


# --- Hồ sơ ---
def person_form(values: dict[str, str]) -> dict:
    return {
        "same": values.get(person.HOME_SAME) == "1",
        "sections": [
            {
                "title": t(title),
                "home": fields[0][0].startswith("home_"),
                "fields": [
                    {
                        "key": key,
                        "label": label,
                        # Câu giải thích nằm dưới ô, còn mẫu ngắn thì nằm mờ trong ô
                        "hint": t(example) if re.search("[a-z]", example) else "",
                        "example": "" if re.search("[a-z]", example) else example,
                        "long": key in person.LONG,
                        "value": values.get(key, ""),
                    }
                    for key, label, example in fields
                ],
            }
            for title, fields in person.SECTIONS
        ],
    }


def person_notes(values: dict[str, str]) -> dict[str, str]:
    return {
        key: t("App chưa điền được mục này: {why}.", why=t(why))
        for key, why in person.problems(values).items()
    }


# --- Đăng ký mới ---
def samples_text(account_id: int) -> str:
    count = scan.count_forms(account_id)
    return t("Đã lưu {n} mẫu form", n=count) if count else t("Chưa lưu mẫu form nào")


def register(store: Store, problem: str) -> dict:
    return {
        "noPerson": not person.load(store),
        "problem": problem,
        "waiting": [
            {"id": a.id, "name": a.name, "samples": samples_text(a.id)}
            for a in store.accounts()
            if a.registering
        ],
    }


def register_problem(store: Store, name: str, url: str) -> str:
    known = store.find(name)
    if not name:
        return t("Cần có tên công ty.")
    if known and not known.registering:
        return t(
            "{name} đã có trong app. Đặt tên khác nếu bạn vẫn muốn đăng ký thêm.", name=known.name
        )
    return "" if url.startswith("https://") else t("Link phải bắt đầu bằng https://")
