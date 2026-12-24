"""Câu trả lời của AI: kiểm từng mục với trang đã gửi, rồi vẽ thành Markdown.

Nội dung đi từ trang web qua AI nên không đáng tin. Mục nào không có bằng chứng thì vẫn giữ nhưng
ghi rõ là chưa chắc, vì bỏ im một hạn chót còn tệ hơn.
"""

import json
import re
import unicodedata
from datetime import date, datetime

from .i18n import full_day, t
from .labels import DOUBTS, TOPICS, TRACKS, guess_track, is_holiday
from .prompt import SUMMARY, WEEKDAYS
from .store import EVENT_KINDS, STAGES, Event, Summary

BOTH = "chung"  # cả hai khối, hoặc trang không nói
MANY = 60  # số mục nhiều nhất giữ lại trong một danh sách


# --- đọc câu trả lời ---
def _object(raw: str) -> dict:
    start, end = raw.find("{"), raw.rfind("}")
    try:
        found = json.loads(raw[start : end + 1], strict=False) if 0 <= start < end else None
    except json.JSONDecodeError:
        found = None
    return found if isinstance(found, dict) else {}


def read_summary(raw: str) -> dict | None:
    """None nếu không có danh sách ngày: khi đó coi như AI chưa trả lời."""
    found = _object(raw)
    return found if isinstance(found.get("su_kien"), list) else None


def read_answer(raw: str) -> dict | None:
    found = _object(raw)
    text = found.get("tra_loi")
    return found if isinstance(text, str) and text.strip() else None


def _words(value: object, limit: int = 200) -> str:
    return " ".join(value.split())[:limit] if isinstance(value, str) else ""


def _items(data: dict, key: str) -> list[dict]:
    found = data.get(key)
    return [i for i in found if isinstance(i, dict)][:MANY] if isinstance(found, list) else []


# --- kiểm bằng chứng ---
def _flat(text: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))


def _with_titles(text: str, pages: dict[str, str]) -> str:
    """AI hay gọi trang bằng id ("t1"), mà người dùng chỉ biết tên trang."""
    text = re.sub(r" ?\(t\d+\)", lambda m: "" if m[0].strip(" ()") in pages else m[0], text)

    def title(match: re.Match) -> str:
        found = pages.get(match[0], "").split("\n")[0]
        return f"「{found}」" if found else match[0]

    return re.sub(r"(?<!\w)t\d+(?!\w)", title, text)


class Evidence:
    """Chữ của các trang đã gửi, để tìm câu gốc."""

    def __init__(self, pages: dict[str, str]):
        self._texts = [_flat(text) for text in pages.values()]

    def has(self, quote: str) -> bool:
        flat = _flat(quote)
        return bool(flat) and any(flat in text for text in self._texts)

    def doubt(self, quote: str, day: date) -> str:
        """Lý do chưa tin được ngày này, xem labels.DOUBTS. Trống là khớp."""
        if not self.has(quote):
            return "quote"
        text = _flat(quote)
        month, number = rf"0?{day.month}", rf"0?{day.day}(?!\d)"
        exact = rf"(?<!\d){month}[月/.\-]{number}"
        in_range = rf"(?<!\d){month}月\d+日[^月]*?(?<!\d){number}日"  # 2月15日(月)~19日(金)
        bare = re.sub(rf"\([{WEEKDAYS}・祝]+\)", "", text)
        if not re.search(exact, text) and not re.search(in_range, bare):
            return "day"
        years = re.findall(rf"(20\d\d)[年/.\-]{month}[月/.\-]{number}", text)
        if years and str(day.year) not in years:
            return "year"
        names = re.findall(rf"{exact}日?(?:[(\[]([{WEEKDAYS}])|([{WEEKDAYS}])曜)", text)
        if names and WEEKDAYS[day.weekday()] not in {a or b for a, b in names}:
            return "weekday"
        return ""


def _time(text: str, kind: str) -> str:
    """Giờ lạ thì để trống chứ không bỏ cả việc: mất giờ còn hơn mất hạn chót."""
    found = re.findall(r"(?<!\d)(\d{1,2}):(\d{2})(?!\d)", unicodedata.normalize("NFKC", text))
    if not found:
        return ""
    hour, minute = map(int, found[-1 if kind == "deadline" else 0])  # khoảng giờ: 13:00~14:00
    if (hour, minute) == (24, 0):
        return "23:59"  # hết ngày hôm đó
    return f"{hour:02}:{minute:02}" if hour < 24 and minute < 60 else ""


def _track(item: dict, text: str) -> str:
    found = item.get("khoi")
    if found == BOTH:
        return ""
    return found if isinstance(found, str) and found in TRACKS else guess_track(text)


def _event(item: dict, evidence: Evidence, today: date, warnings: list[str]) -> dict | None:
    kind, quote = _words(item.get("loai")), _words(item.get("goc"))
    title = _words(item.get("viec")) or quote
    if not title:
        return None
    if kind not in EVENT_KINDS:
        kind = "event"
    try:
        day = datetime.strptime(_words(item.get("ngay")), "%Y-%m-%d").date()
    except ValueError:
        warnings.append(t("AI ghi sai ngày nên app không đưa vào dashboard: {title}", title=title))
        return None
    if kind != "deadline" and is_holiday(quote, title):
        return None
    doubt = evidence.doubt(item.get("goc") if quote else "", day)
    if day < today:
        if doubt:  # có thể nhầm năm, nên không bỏ im
            when = full_day(day)
            text = t(
                "AI ghi ngày đã qua ({when}), bạn xem lại trên mypage: {title}",
                when=when,
                title=title,
            )
            warnings.append(text)
        return None
    topic, twin = item.get("nhom"), item.get("trung")
    return {
        "loai": kind,
        "ngay": f"{day:%Y-%m-%d}",
        "gio": _time(_words(item.get("gio")), kind),
        "nhom": topic if isinstance(topic, str) and topic in TOPICS else "",
        "khoi": _track(item, f"{title}\n{quote}"),
        "viec": title,
        "dia_diem": _words(item.get("dia_diem"), 80),
        "goc": quote,
        "nghi": doubt,
        "nam_suy_ra": item.get("nam_suy_ra") is True,
        "trung": twin if type(twin) is int else 0,
    }


def check(data: dict, pages: dict[str, str], today: date) -> dict:
    """Bản đã kiểm, là thứ được lưu. pages: chữ đã gửi cho AI, theo id."""
    evidence, warnings = Evidence(pages), []
    for text in data.get("canh_bao") if isinstance(data.get("canh_bao"), list) else []:
        if text := _with_titles(_words(text, 300), pages):
            warnings.append(text)
    events = [
        event
        for item in _items(data, "su_kien")
        if (event := _event(item, evidence, today, warnings))
    ]
    news = [
        {"y": text, "khoi": _track(item, text)}
        for item in _items(data, "tin_moi")
        if (text := _with_titles(_words(item.get("y"), 400), pages))
    ]
    todo = [
        {
            "viec": text,
            "khoi": _track(item, text),
            "goc": _words(item.get("goc")),
            "nghi": "" if evidence.has(str(item.get("goc") or "")) else "quote",
        }
        for item in _items(data, "viec_can_lam")
        if (text := _words(item.get("viec")))
    ]
    stage, proof = data.get("buoc"), data.get("buoc_goc")
    known = isinstance(stage, str) and stage in STAGES and isinstance(proof, str)
    status = data.get("tinh_trang")
    status = status if isinstance(status, dict) else {}
    return {
        "mau": SUMMARY,
        "tin": news,
        "su_kien": events,
        "can_lam": todo,
        "buoc": stage if known and evidence.has(proof) else "",
        "tinh_trang": {key: _with_titles(_words(status.get(key), 120), pages) for key in TRACKS},
        "canh_bao": warnings[:MANY],
        "thu": [],
    }


def events_of(digest: dict) -> list[Event]:
    return [
        Event(
            e["loai"], e["ngay"], e["gio"], e["viec"], e["goc"],
            track=e["khoi"], topic=e["nhom"], doubt=e["nghi"], twin=e["trung"],
        )
        for e in digest["su_kien"]
    ]  # fmt: skip


# --- vẽ ---
def _escape(text: str) -> str:
    """Chữ từ web và AI không được thành định dạng hay danh sách con."""
    text = re.sub(r"([\\`*_\[\]<>#|~])", r"\\\1", text)
    return re.sub(r"^(\d+)([.)])|^([-+])", lambda m: f"{m[1] or ''}\\{m[2] or m[3]}", text)


def _tail(item: dict, say) -> str:
    quote = f" 「{say(item['goc'])}」" if item["goc"] and item["goc"] != item["viec"] else ""
    if item["nghi"]:
        quote += f" **{t('Chưa chắc')}**: {t(DOUBTS[item['nghi']])}."
    return quote


def _event_line(e: dict, say) -> str:
    when = f"{full_day(datetime.strptime(e['ngay'], '%Y-%m-%d'))} {e['gio']}".strip()
    about = [say(e["dia_diem"]), t(TRACKS[e["khoi"]]) if e["khoi"] else ""]
    if e["nam_suy_ra"]:
        about.append(t("trang không ghi năm"))
    about = ", ".join(filter(None, about))
    new = f"**{t('Mới')}** · " if e.get("moi") else ""
    return f"**{when}**: {new}{say(e['viec'])}{f' ({about})' if about else ''}{_tail(e, say)}"


def render(digest: dict, track: str = "", plain: bool = False) -> str:
    """Bản tóm tắt bằng ngôn ngữ của giao diện, chỉ gồm việc của khối đang chọn và việc chung.

    plain: để gửi lại cho AI, không cần thoát ký tự Markdown.
    """
    say = (lambda text: text) if plain else _escape

    def mine(key: str) -> list[dict]:
        return [i for i in digest[key] if not track or i["khoi"] in ("", track)]

    events = sorted(mine("su_kien"), key=lambda e: (e["ngay"], e["gio"] or "24:00"))
    due = [_event_line(e, say) for e in events if e["loai"] == "deadline"]
    ahead = [_event_line(e, say) for e in events if e["loai"] != "deadline"]
    state = [f"{t('Bước tuyển chọn')}: {t(STAGES[digest['buoc']])}"] if digest["buoc"] else []
    state += [
        f"{t('Công ty đang nhận')} ({t(TRACKS[key])}): {say(text)}"
        for key, text in digest["tinh_trang"].items()
        if text and track in ("", key)
    ]
    todo = [
        f"{f'**{t("Mới")}** · ' if i.get('moi') else ''}{say(i['viec'])}{_tail(i, say)}"
        for i in mine("can_lam")
    ]
    sections = [
        (t("Cần chú ý"), [say(text) for text in digest["canh_bao"]], False),
        (t("Tin mới"), [say(i["y"]) for i in mine("tin")], True),
        (t("Hạn chót", n=2), due, True),
        (t("Sự kiện sắp tới"), ahead, True),
        (t("Trạng thái tuyển chọn của tôi"), state, True),
        (t("Việc tôi cần làm"), todo, True),
        (t("Thư app đã mở"), [say(title) for title in digest["thu"]], False),
    ]
    return "\n\n".join(
        f"## {name}\n" + ("\n".join(f"- {line}" for line in lines) or t("Không có"))
        for name, lines, always in sections
        if lines or always
    )


def text_of(summary: Summary, track: str = "", plain: bool = False) -> str:
    """Bản tóm tắt cũ chỉ có chữ do AI viết sẵn."""
    return render(json.loads(summary.data), track, plain) if summary.data else summary.text


def answer_text(raw: str, pages: dict[str, str]) -> str:
    """Câu trả lời trong khung chat, kèm lời nhắc nếu có câu trích không tìm thấy."""
    found = read_answer(raw)
    if found is None:
        return raw.strip()
    evidence = Evidence(pages)
    quotes = [text for i in _items(found, "trich") if (text := _words(i.get("goc")))]
    lost = [f"「{_escape(text)}」" for text in quotes if not evidence.has(text)]
    names = {key: _escape(text.split("\n")[0]) for key, text in pages.items()}
    text = _with_titles(found["tra_loi"].strip(), names)
    if lost:
        note = t("AI trích câu mà app không tìm thấy trong trang, nên bạn kiểm tra lại:")
        text += f"\n\n**{t('Chưa chắc')}**: {note} {' '.join(lost[:3])}"
    return text
