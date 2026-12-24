"""AI giúp viết ES: đọc và kiểm câu trả lời của AI trước khi cho người dùng xem.

AI chỉ đưa gợi ý. Con số không có trong bài của người dùng, câu chép từ trang công ty, chỗ còn phải
tự điền đều được app nêu ra. Không phụ thuộc Qt.
"""

import re
import unicodedata

from . import i18n
from .digest import _flat, _items, _object, _words
from .i18n import t
from .redact import HIDDEN

WORK = {"review": "gop_y", "fit": "vua_so_chu", "draft": "soan_nhap"}  # việc -> tên trong prompt
MANY = 8  # số mục nhiều nhất hiện ra
LONG = 6000
COPIED = 20  # trùng chừng này chữ liền nhau với trang công ty thì coi là chép
LEAST_FULL = 0.9  # nhà tuyển dụng Nhật thường muốn bài dài từ 90% giới hạn
HOLE = re.compile(rf"【要記入[^】]*】|{re.escape(HIDDEN)}")


def count_chars(text: str) -> int:
    """ES Nhật đếm cả dấu câu, không đếm xuống dòng."""
    return len(text.replace("\n", ""))


def read(raw: str, kind: str) -> dict | None:
    """None nếu thiếu thứ người dùng đang chờ."""
    found = _object(raw)
    text = found.get("ban_viet")
    if kind == "review":
        return found if isinstance(found.get("gop_y"), list) else None
    return found if isinstance(text, str) and text.strip() else None


def read_well(raw: str, kind: str) -> dict | None:
    """Như read, thêm: giải thích phải theo ngôn ngữ giao diện, AI hay quên và viết tiếng Nhật."""
    found = read(raw, kind)
    if found is None or i18n.language() == "ja":
        return found
    reasons = [_words(item.get("ly_do")) for item in _items(found, "gop_y")]
    japanese = [text for text in reasons if re.search("[ぁ-ん]", text) and _latin(text) < 0.3]
    return None if len(japanese) * 2 > len(reasons) else found


def _latin(text: str) -> float:
    return sum(c.isalpha() and c < "぀" for c in text) / len(text)


def find(quote: str, text: str) -> re.Match | None:
    """Tìm đoạn AI chép lại, dù khác khoảng trắng."""
    chars = "".join(quote.split())
    return re.search(r"\s*".join(map(re.escape, chars)), text) if chars else None


def _hidden(shown: str, original: str) -> list[str]:
    """Những chữ đã bị che, theo thứ tự. shown: bản đã che của original."""
    if HIDDEN not in shown:
        return []
    parts = map(re.escape, shown.split(HIDDEN))
    found = re.fullmatch("(.{1,60}?)".join(parts), original, re.S)
    return list(found.groups()) if found else []


def _put_back(text: str, words: list[str]) -> str:
    """Trả chữ bị che về chỗ cũ, chỉ khi biết chắc chỗ nào là chữ nào."""
    if words and len(set(words)) == 1:
        return text.replace(HIDDEN, words[0])
    if text.count(HIDDEN) == len(words):
        for word in words:
            text = text.replace(HIDDEN, word, 1)
    return text


def _numbers(text: str) -> list[str]:
    return re.findall(r"\d+", unicodedata.normalize("NFKC", HOLE.sub(" ", text)).replace(",", ""))


def new_numbers(text: str, sources: list[str]) -> list[str]:
    """Con số AI viết ra mà không có trong nguồn nào: có thể là bịa."""
    known = {number for source in sources for number in _numbers(source)}
    return [n for n in dict.fromkeys(_numbers(text)) if n not in known]


def copied(text: str, company: str, own: list[str]) -> str:
    """Đoạn đầu tiên giống hệt trang công ty, mà người dùng chưa từng viết."""
    text, company, own = _flat(text), _flat(company), [_flat(o) for o in own]
    for i in range(len(text) - COPIED + 1):
        part = text[i : i + COPIED]
        if part in company and not any(part in o for o in own):
            return part
    return ""


def _doubts(text: str, company: str, own: list[str]) -> list[str]:
    said = []
    if numbers := new_numbers(text, [*own, company]):
        numbers = ", ".join(numbers)
        said.append(t("Con số không có trong bài của bạn: {numbers}", numbers=numbers))
    if part := copied(text, company, own):
        said.append(t("Giống hệt chữ của công ty: 「{part}…」", part=part))
    return said


def check(
    kind: str, found: dict, written: str, sent: dict[str, str], names: dict[str, str]
) -> dict:
    """Bản cho người dùng xem. written: bài đang mở, chưa che gì.

    sent: chữ đã gửi, gồm cau_tra_loi, cong_ty và các câu khác trong kho. names: tên của các câu đó.
    """
    shown, company = sent["cau_tra_loi"], sent["cong_ty"]
    own = [shown, *(sent[key] for key in names)]
    words = _hidden(shown, written)
    notes = []
    for item in _items(found, "gop_y")[:MANY]:
        quote, fix = _words(item.get("goc"), LONG), _words(item.get("sua"), LONG)
        place = find(quote, shown)
        source = next((name for key, name in names.items() if find(quote, sent[key])), "")
        note = {"quote": quote, "fix": fix, "why": _words(item.get("ly_do"), 400), "doubts": []}
        if kind == "review":
            if not fix or fix == quote:
                continue
            note["doubts"] = _doubts(fix, company, own)
        else:
            note["fix"] = ""
        if place:
            first = shown[: place.start()].count(HIDDEN)
            mine = words[first : first + place[0].count(HIDDEN)]
            note |= {"quote": _put_back(place[0], mine), "fix": _put_back(note["fix"], mine)}
        if kind == "draft":
            note["source"] = t("Câu đang mở") if place else source
        note["found"] = bool(place) or (kind == "draft" and bool(source))
        notes.append(note)
    text = str(found.get("ban_viet")).strip()[:LONG] if kind != "review" else ""
    doubts = _doubts(text, company, own)
    text = _put_back(text, words)
    missing = found.get("can_bo_sung")
    missing = [_words(m, 500) for m in missing] if isinstance(missing, list) else []
    return {
        "kind": kind,
        "notes": notes,
        "missing": [m for m in missing if m][:MANY],
        "text": text,
        "count": count_chars(text),
        "holes": len(HOLE.findall(text)),
        "doubts": doubts,
    }
