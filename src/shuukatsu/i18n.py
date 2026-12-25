"""Ngôn ngữ của giao diện: Việt, Anh, Nhật.

Chữ trong code là tiếng Việt, và chính câu đó là khóa tra trong locale/<ngôn ngữ>.json. Thiếu bản
dịch thì vẫn hiện được câu tiếng Việt. Chỉ dịch chữ của app: chữ từ mypage và từ AI giữ nguyên.

- `t("còn {n} ngày", n=3)`: câu viết ngay tại chỗ hiện ra.
- `translate(câu)`: câu đã ghép sẵn ở nơi khác (đăng nhập, điền form, đọc thư). Dịch lúc hiện, nhờ
  vậy các phần đó không phải biết gì về ngôn ngữ.
"""

import json
import re
from datetime import date, datetime
from functools import cache
from pathlib import Path

FOLDER = Path(__file__).parent / "locale"
SOURCE = "vi"
SETTING = "language"  # tên cài đặt trong cơ sở dữ liệu
FOR_OTHERS = "en"  # Windows không dùng thứ tiếng nào app có
LANGUAGES = {"vi": "Tiếng Việt", "en": "English", "ja": "日本語"}

_DAYS = {
    "vi": ("T2", "T3", "T4", "T5", "T6", "T7", "CN"),
    "en": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
    "ja": tuple("月火水木金土日"),
}
_LONG_DAYS = {
    "vi": ("Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"),
    "en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
}
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_LONG_MONTHS = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)  # fmt: skip

_HOLE = re.compile(r"\{(\w+)\}")
_NUMBERS = ("n", "limit")
# Chỗ cắt một thông báo dài, và chữ nối lại
_CUTS = ((r"(?<=[.!?]) ", " "), (r"(?<=; )", ""), (r"(?<=, )", ""), (r"(?<=\n)", ""))
_language = SOURCE


def language() -> str:
    return _language


def choose(name: str) -> None:
    global _language
    _language = name if name in LANGUAGES else SOURCE


def closest(wanted: list[str]) -> str:
    """Thứ tiếng app có, theo thứ tự ưu tiên của Windows: ["de-DE", "ja-JP"] -> ja."""
    known = (name.replace("_", "-").split("-")[0].lower() for name in wanted)
    return next((name for name in known if name in LANGUAGES), FOR_OTHERS)


@cache
def _load(name: str) -> dict[str, str | list[str]]:
    if name == SOURCE:
        return {}
    return json.loads((FOLDER / f"{name}.json").read_text(encoding="utf-8"))


def catalog() -> dict[str, str | list[str]]:
    """Bảng dịch của ngôn ngữ đang chọn: câu gốc -> câu dịch, hoặc [số ít, số nhiều] theo `n`.

    Không đưa `n` thì lấy số ít.
    """
    return _load(_language)


def t(text: str, /, **values: object) -> str:
    found = catalog().get(text, text)
    if isinstance(found, list):
        found = found[0 if values.get("n", 1) == 1 else 1]
    return found.format(**values) if values else found


@cache
def _patterns(name: str) -> list[tuple[re.Pattern, str]]:
    """Các câu có chỗ trống, câu nhiều chữ cố định nhất đứng trước."""
    keys = sorted(
        (key for key in _load(name) if _HOLE.search(key)),
        key=lambda key: len(_HOLE.sub("", key)),
        reverse=True,
    )
    patterns = []
    for key in keys:
        parts = _HOLE.split(key)  # chữ, tên, chữ, tên, chữ...
        regex = ""
        for i, part in enumerate(parts):
            if i % 2 == 0:
                regex += re.escape(part)
            elif part in _NUMBERS:
                regex += rf"(?P<{part}>\d+)"
            elif key.endswith(f"{{{part}}}"):
                regex += f"(?P<{part}>.+)"
            else:  # chỗ trống ở giữa không được nuốt luôn câu sau
                regex += rf"(?P<{part}>(?:(?!\. ).)+?)"
        patterns.append((re.compile(regex, re.S), key))
    return patterns


def translate(message: str) -> str:
    """Dịch một câu đã ghép sẵn. Không nhận ra thì thử từng câu, từng vế, rồi để nguyên."""
    if _language == SOURCE or not message:
        return message
    if message in catalog():
        return t(message)
    for pattern, key in _patterns(_language):
        if match := pattern.fullmatch(message):
            values = {
                name: int(value) if name == "n" else translate(value)
                for name, value in match.groupdict().items()
            }
            return t(key, **values)
    for cut, gap in _CUTS:
        pieces = [piece for piece in re.split(cut, message) if piece]
        if len(pieces) > 1:
            return ("" if _language == "ja" else gap).join(map(_piece, pieces))
    return message


def _piece(text: str) -> str:
    """Một vế của câu dài: bỏ dấu ở cuối, chữ hoa ở đầu rồi mới tra."""
    found = translate(text)
    if found != text:
        return found
    core = text.rstrip(" ,;.\n")
    tail = text[len(core) :]
    if _language == "ja":
        tail = tail.replace("; ", "。").replace(", ", "、").replace(".", "。")
    for word in (core, core[:1].lower() + core[1:]):
        if core and (found := translate(word)) != word:
            if word != core:
                found = found[:1].upper() + found[1:]
            return found + tail
    return text


def listed(*parts: str) -> str:
    """Nối vài mục ngắn trên một dòng, theo dấu câu của ngôn ngữ đang chọn."""
    return ("、" if _language == "ja" else ", ").join(filter(None, parts))


# --- ngày tháng ---
def day_about(when: datetime) -> str:
    """Dòng nhỏ dưới số ngày: thứ và tháng."""
    day = _DAYS[_language][when.weekday()]
    if _language == "ja":
        return f"{when.month}月({day})"
    if _language == "en":
        return f"{day}, {_MONTHS[when.month - 1]}"
    return f"{day}, th.{when.month}"


def long_day(when: datetime) -> str:
    if _language == "ja":
        return f"{when.month}月{when.day}日({_DAYS['ja'][when.weekday()]})"
    day = _LONG_DAYS[_language][when.weekday()]
    if _language == "en":
        return f"{day}, {when.day} {_LONG_MONTHS[when.month - 1]}"
    return f"{day}, {when.day} tháng {when.month}"


def full_day(when: date) -> str:
    """Có cả thứ và năm, cho bản tóm tắt đọc lại sau này."""
    day = _DAYS[_language][when.weekday()]
    if _language == "ja":
        return f"{when.year}年{when.month}月{when.day}日({day})"
    if _language == "en":
        return f"{day}, {when.day} {_MONTHS[when.month - 1]} {when.year}"
    return f"{day} {when:%d/%m/%Y}"


def month(when: datetime) -> str:
    if _language == "ja":
        return f"{when.month}月"
    return _MONTHS[when.month - 1] if _language == "en" else f"tháng {when.month}"


def short_day(when: datetime) -> str:
    if _language == "ja":
        return f"{when.month}/{when.day}"
    if _language == "en":
        return f"{when.day} {_MONTHS[when.month - 1]}"
    return f"{when:%d/%m}"


def moment(when: datetime | str) -> str:
    """Ngày và giờ. Chuỗi thì theo dạng ghi trong store: YYYY-MM-DD HH:MM."""
    if isinstance(when, str):
        when = datetime.strptime(when, "%Y-%m-%d %H:%M")
    return f"{short_day(when)} {when:%H:%M}"
