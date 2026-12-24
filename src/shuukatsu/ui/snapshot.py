"""Những gì vỏ HTML được biết: đổi dữ liệu trong store thành dict chỉ gồm các trường cần hiện.

Không bao giờ đưa cả Account sang vỏ, vì trong đó có login ID. URL cũng chỉ đưa tên miền, vì link
mypage có thể kèm mã riêng của người dùng. tests/test_bridge.py kiểm tra việc này.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urlsplit

from ..autologin import MAX_FAILS
from ..digest import text_of
from ..i18n import day_about, listed, moment, short_day, t, translate
from ..labels import DOUBTS, TRACKS
from ..store import EVENT_KINDS, STAGES, Account, Event, Store
from ..view import View
from .company_list import countdown, detail
from .dashboard import KEEP_OVERDUE, SOON, URGENT
from .theme import initial
from .updater import NOTHING_NEW, Updater

STATE_TEXTS = {
    "waiting": "Đang chờ tới lượt",
    "opening": "Đang mở mypage",
    "reading": "Đang đọc thư",
    "asking": "Đang chờ AI tóm tắt",
    "done": "Xong",
    "attention": "Cần bạn xem",
}
BUSY = ("waiting", "opening", "reading", "asking")
PATH = ("entry", "es", "test", "interview", "offer")  # các bước nối nhau, "closed" đứng riêng
SUMMARIES = 20
LATER = 8  # số việc xa hơn một tuần hiện ở trang Sự kiện sắp tới, còn lại xem ở Dashboard
_LINK = re.compile(r"(?:https?://)?(?P<host>[\w-]+(?:\.[\w-]+)+)(?::\d+)?[/?]\S*", re.ASCII)


@dataclass
class Live:
    """Những thứ chỉ có trong bộ nhớ lúc app đang chạy, không nằm trong store."""

    states: dict[int, str] = field(default_factory=dict)  # lượt cập nhật đang chạy
    problems: dict[int, str] = field(default_factory=dict)  # site đang chờ người dùng việc gì


def only_host(text: str) -> str:
    """Trang không có tiêu đề thì Chromium lấy URL làm tiêu đề. Chỉ giữ tên miền của URL đó."""
    return _LINK.sub(lambda link: link["host"], text)


def _is_near(event: Event, now: datetime) -> bool:
    days = (event.when().date() - now.date()).days
    return event.kind == "deadline" and event.when() >= now and days <= URGENT


def _is_overdue(event: Event, now: datetime) -> bool:
    return event.kind == "deadline" and now - KEEP_OVERDUE <= event.when() < now


def _coming(store: Store, view: View, now: datetime) -> dict[int, Event]:
    """Việc sắp tới gần nhất của từng công ty, theo khối đang chọn."""
    coming: dict[int, Event] = {}
    for event in store.events():
        if event.status == "open" and event.when() >= now and view.in_track(event):
            coming.setdefault(event.account_id, event)
    return coming


# --- danh sách công ty ---
def folders(store: Store) -> list[dict]:
    return [{"id": f.id, "name": f.name, "open": f.is_open} for f in store.folders()]


def company_rows(store: Store, live: Live, now: datetime) -> list[dict]:
    coming = _coming(store, View.load(store), now)
    news = store.unread_news()
    return [_row(a, coming.get(a.id), len(news.get(a.id, [])), live, now) for a in store.accounts()]


def _row(account: Account, coming: Event | None, news: int, live: Live, now: datetime) -> dict:
    text, _tone = detail(account, coming)
    state, problem = live.states.get(account.id, ""), live.problems.get(account.id, "")
    mark = "quiet"
    if state in BUSY:
        mark, text = "busy", t(STATE_TEXTS[state])
    elif account.registering:
        mark = "draft"
    elif account.login_fails >= MAX_FAILS:
        mark = "you"
    elif problem:
        mark, text = "you", translate(problem)
    elif not account.url:
        mark = "draft"
    elif coming and _is_near(coming, now):
        mark = "soon"
    elif news:
        mark, text = "news", t("{n} dòng mới", n=news)
    return {
        "id": account.id,
        "name": account.name,
        "initial": initial(account.name),
        "note": account.note,
        "favorite": account.favorite,
        "folder": account.folder_id or 0,
        "news": news,
        "mark": mark,
        "text": text[0].upper() + text[1:],
    }


# --- sự kiện sắp tới ---
def home(store: Store, live: Live, now: datetime) -> dict:
    """Trang đầu: việc gấp phải tự làm, rồi mọi việc còn lại theo ngày."""
    view, names = View.load(store), {a.id: a.name for a in store.accounts()}
    urgent = attention(store, live, now)
    soon, later = [], []
    for event in store.events():
        if event.status != "open" or event.when() < now or not view.shows(event):
            continue
        if _is_near(event, now):
            continue  # đã nằm ở khối việc gấp
        row = event_row(event, now) | {"company": names[event.account_id], "at": event.account_id}
        (soon if event.when().date() <= (now + SOON).date() else later).append(row)
    return {"urgent": urgent, "soon": soon, "later": later[:LATER], "more": len(later[LATER:])}


def attention(store: Store, live: Live, now: datetime, only: int | None = None) -> list[dict]:
    """Việc người dùng phải tự làm: site đang chờ, hạn chót gần. Gấp nhất ở đầu.

    only: chỉ của một công ty.
    """
    view, accounts = View.load(store), {a.id: a for a in store.accounts()}
    shown = {i: a for i, a in accounts.items() if only in (None, i)}
    items = [item for account in shown.values() if (item := _site_item(account, live))]
    late, near = [], []
    for event in store.events(only):
        if event.status != "open" or not (view.shows(event) or only is not None):
            continue
        if not view.in_track(event):
            continue
        if _is_overdue(event, now):
            late.append(event)
        elif _is_near(event, now):
            near.append(event)
    for event in (*near, *late):
        account = accounts[event.account_id]
        items.append(
            {
                "key": f"event-{event.id}",
                "kind": "late" if event in late else "deadline",
                "id": account.id,
                "company": account.name,
                "title": event.title,
                "text": _left(event, now),
                "event": event_row(event, now),
            }
        )
    return items


def _left(event: Event, now: datetime) -> str:
    if event.when() < now:
        return t("Đã quá hạn")
    left = countdown(event, now)
    return listed(left[0].upper() + left[1:], event.time)


def _site_item(account: Account, live: Live) -> dict | None:
    if account.registering or live.states.get(account.id) in BUSY:
        return None
    problem = live.problems.get(account.id, "")
    failed = account.login_fails >= MAX_FAILS
    if not failed and not problem:
        return None
    return {
        "key": f"site-{account.id}",
        "kind": "login" if failed else "site",
        "id": account.id,
        "company": account.name,
        "title": t("Đăng nhập không thành công") if failed else t("Mypage đang chờ bạn"),
        "text": (
            t(
                "App đã thử {n} lần nên không thử nữa. "
                "Kiểm tra ID và mật khẩu, rồi mở mypage để thử lại.",
                n=account.login_fails,
            )
            if failed
            else translate(problem)
        ),
        "canEdit": failed or not account.login_id,
    }


# --- trang công ty ---
def event_row(event: Event, now: datetime, old: Event | None = None) -> dict:
    when = event.when()
    return {
        "id": event.id,
        "kind": event.kind,
        "label": t(EVENT_KINDS[event.kind]),
        "day": f"{when.day:02}",
        "about": day_about(when),
        "time": event.time,
        "title": event.title,
        "original": event.original if event.original != event.title else "",
        "track": t(TRACKS[event.track]) if event.track in TRACKS else "",
        "doubt": f"{t('Chưa chắc')}: {t(DOUBTS[event.doubt])}" if event.doubt in DOUBTS else "",
        "left": _left(event, now) if event.status == "open" else t("Đã xong"),
        "near": event.status == "open" and _is_near(event, now),
        "past": when < now,
        "done": event.status == "done",
        "moved": f"{short_day(old.when())} {old.time}".strip() if old else "",
    }


def company(store: Store, account_id: int, live: Live, now: datetime) -> dict:
    account, view = store.account(account_id), View.load(store)
    events = [e for e in store.events(account_id) if e.status != "hidden"]
    mine = [e for e in events if view.in_track(e)]
    by_id = {e.id: e for e in events if e.status == "open"}
    ahead = [e for e in mine if e.status == "open" and (e.when() >= now or _is_overdue(e, now))]
    done = [e for e in mine if e.status == "done" and e.when() >= now - KEEP_OVERDUE]
    away = sum(e.status == "open" and e.when() >= now and not view.in_track(e) for e in events)
    summaries = store.summaries(account_id)[:SUMMARIES]
    state = live.states.get(account_id, "")
    return {
        "id": account_id,
        "name": account.name,
        "initial": initial(account.name),
        "note": account.note,
        "status": view.status(account),
        "host": urlsplit(account.url).hostname or "",
        "favorite": account.favorite,
        "registering": account.registering,
        "busy": t(STATE_TEXTS[state]) if state in BUSY else "",
        "attention": attention(store, live, now, only=account_id),
        "stage": _stage(account, store.stages()[account_id]),
        "events": [event_row(e, now, by_id.get(e.moved_from)) for e in ahead],
        "done": [event_row(e, now) for e in done],
        "away": t("{n} việc của khối kia đang ẩn.", n=away) if away else "",
        "summaries": [
            {"id": s.id, "when": moment(s.created_at), "text": text_of(s, view.track)}
            for s in summaries
        ],
    }


def _stage(account: Account, stage: str) -> dict:
    reached = PATH.index(stage) if stage in PATH else -1
    hint = account.stage_hint if account.stage_hint != stage else ""
    return {
        "key": stage,
        "closed": stage == "closed",
        "hint": t(STAGES[hint]) if hint else "",
        "hintKey": hint,
        "steps": [
            {
                "key": key,
                "label": t(STAGES[key]),
                "state": "now" if i == reached else "past" if i < reached else "next",
            }
            for i, key in enumerate(PATH)
        ],
    }


# --- cập nhật tất cả ---
def update_run(store: Store, updater: Updater) -> dict:
    """Từng công ty của lượt đang chạy hoặc vừa xong."""
    states, texts = updater.states(), {o.account_id: o.text for o in updater.outcomes}
    rows = [
        {
            "id": a.id,
            "company": a.name,
            "initial": initial(a.name),
            "state": states[a.id],
            "text": translate(texts.get(a.id, STATE_TEXTS[states[a.id]])),
            "quiet": texts.get(a.id) == NOTHING_NEW,
        }
        for a in store.accounts()
        if a.id in states
    ]
    return {
        "running": updater.running,
        "status": translate(updater.status()) if updater.running else "",
        "done": len(updater.outcomes),
        "total": updater.total,
        "rows": rows,
    }
