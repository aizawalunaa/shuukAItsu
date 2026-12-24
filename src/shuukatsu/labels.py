"""Nhãn của sự kiện: khối (bunkei, rikei) và nhóm (intern, senko, seminar).

AI gắn nhãn khi tóm tắt. Hàm guess_* chỉ dùng cho sự kiện cũ, hoặc khi AI không ghi nhãn.
"""

import re
import unicodedata

TRACKS = {"bun": "Bunkei", "ri": "Rikei"}  # trống là chung cho cả hai, hoặc trang không nói
TOPICS = {
    "intern": "Intern",
    "senko": "Senko",
    "seminar": "Seminar",
    "other": "Khác",
}

# Vì sao app chưa tin một mục AI đưa ra: đối chiếu với đúng trang đã gửi (digest.Evidence)
DOUBTS = {
    "quote": "không thấy câu gốc trong trang",
    "day": "câu gốc không ghi ngày này",
    "year": "câu gốc ghi năm khác",
    "weekday": "ngày không khớp với thứ trong câu gốc",
}

_BUN = re.compile(r"文系|事務系|事務職|営業系|スタッフ系|bunkei|hành chính|khối văn", re.I)
_RI = re.compile(r"理系|技術系|技術職|rikei|kỹ thuật|khối tự nhiên", re.I)
_INTERN = re.compile(r"インターン|intern|thực tập|就業体験|仕事体験|[2-9]\s*days", re.I)
_SENKO = re.compile(
    r"選考|エントリー|\bES\b|\bentry\b|適性検査|テスト|\bSPI\b|\btest\b|面接|面談|phỏng vấn|内定",
    re.I,
)
_SEMINAR = re.compile(
    r"説明会|セミナー|見学|交流会|座談会|イベント|seminar|sự kiện|giới thiệu|tham quan|giao lưu",
    re.I,
)

_STEP = re.compile(r"(.*?(?:ステップ|step))\s*\d", re.I)
_HOLIDAY = re.compile(r"年末年始|(冬期|冬季|夏期|夏季|会社)?(休業|休暇)|会社休日")
_NOT_HOLIDAY = re.compile(r"インターン|締切|選考")  # 冬期休暇を利用したインターンシップ


def guess_track(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    bun, ri = bool(_BUN.search(text)), bool(_RI.search(text))
    return "" if bun == ri else "bun" if bun else "ri"


def guess_topic(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    if _INTERN.search(text):
        return "intern"
    # "選考説明会" là buổi giới thiệu, nên xét seminar trước
    if _SEMINAR.search(text):
        return "seminar"
    return "senko" if _SENKO.search(text) else "other"


def step_series(original: str) -> str:
    """Tên chung của các vòng cùng một đợt: 選考ステップ1 và 選考ステップ2 đều là 選考ステップ."""
    match = _STEP.match(unicodedata.normalize("NFKC", original))
    return match.group(1).strip().casefold() if match else ""


def is_holiday(original: str, title: str) -> bool:
    """Công ty nghỉ thì không phải việc của người dùng."""
    if _NOT_HOLIDAY.search(unicodedata.normalize("NFKC", original)):
        return False
    return bool(_HOLIDAY.search(original)) or bool(re.search(r"nghỉ (lễ|tết|đông|hè)", title, re.I))
