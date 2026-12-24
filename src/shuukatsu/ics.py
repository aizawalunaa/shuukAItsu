"""Đưa sự kiện sang lịch: file .ics (RFC 5545) cho mọi loại lịch, hoặc link Google Calendar."""

from datetime import UTC, datetime, timedelta, timezone
from urllib.parse import quote, urlencode

from .i18n import t
from .labels import DOUBTS
from .store import EVENT_KINDS, Event

JST = timezone(timedelta(hours=9))  # giờ trên mypage là giờ Nhật, Nhật không có giờ mùa hè
DEADLINE_BLOCK = timedelta(minutes=30)
EVENT_LENGTH = timedelta(hours=1)  # trang thường không ghi giờ kết thúc theo cách đọc được


def _escape(text: str) -> str:
    text = text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    return text.replace("\r\n", "\\n").replace("\n", "\\n")


def _fold(line: str) -> str:
    """Mỗi dòng tối đa 75 byte, không cắt giữa một chữ tiếng Nhật."""
    parts, size = [""], 0
    for char in line:
        width = len(char.encode("utf-8"))
        if size + width > 74:
            parts.append(" ")
            size = 1
        parts[-1] += char
        size += width
    return "\r\n".join(parts)


def _utc(moment: datetime) -> str:
    return moment.replace(tzinfo=JST).astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def _times(event: Event) -> tuple[str, str]:
    """Bắt đầu và kết thúc. Không ghi giờ thì là cả ngày, viết dạng YYYYMMDD."""
    when = event.when()
    if not event.time:
        return f"{when:%Y%m%d}", f"{when + timedelta(days=1):%Y%m%d}"
    if event.kind == "deadline":  # khối 30 phút kết thúc đúng lúc hết hạn
        return _utc(when - DEADLINE_BLOCK), _utc(when)
    return _utc(when), _utc(when + EVENT_LENGTH)


def _title(event: Event) -> str:
    if event.kind != "deadline":
        return event.title
    due = t("Hạn {time}", time=event.time) if event.time else t("Hạn")
    return f"{due}: {event.title}"


def _doubt(event: Event) -> str:
    reason = DOUBTS.get(event.doubt)
    return f"{t('Chưa chắc')}: {t(reason)}" if reason else ""


def _detail(event: Event, company: str) -> str:
    return "\n".join(
        filter(None, [t(EVENT_KINDS[event.kind]), company, event.original, _doubt(event)])
    )


def _event(event: Event, company: str, stamp: str) -> list[str]:
    start, end = _times(event)
    kind = "" if event.time else ";VALUE=DATE"
    return [
        "BEGIN:VEVENT",
        f"UID:event-{event.id}@shuukatsu.local",  # cố định, để nhập lại không thành sự kiện khác
        f"DTSTAMP:{stamp}",
        f"DTSTART{kind}:{start}",
        f"DTEND{kind}:{end}",
        f"SUMMARY:{_escape(f'{_title(event)} ({company})')}",
        f"DESCRIPTION:{_escape(_detail(event, company))}",
        "BEGIN:VALARM",
        "ACTION:DISPLAY",
        f"DESCRIPTION:{_escape(_title(event))}",
        "TRIGGER:-P1D",
        "END:VALARM",
        "END:VEVENT",
    ]


def google_url(event: Event, company: str) -> str:
    """Trang tạo sự kiện của Google Calendar, đã điền sẵn. Người dùng tự bấm Lưu ở đó."""
    fields = {
        "action": "TEMPLATE",
        "text": f"{_title(event)} ({company})",
        "dates": "/".join(_times(event)),
        "details": _detail(event, company),
    }
    return "https://calendar.google.com/calendar/render?" + urlencode(fields, quote_via=quote)


def build(events: list[Event], companies: dict[int, str], now: datetime | None = None) -> str:
    stamp = (now or datetime.now(UTC)).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//shuukatsu//VI", "CALSCALE:GREGORIAN"]
    for event in events:
        lines += _event(event, companies[event.account_id], stamp)
    lines.append("END:VCALENDAR")
    return "\r\n".join(map(_fold, lines)) + "\r\n"
