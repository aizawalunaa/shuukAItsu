"""So trang đầu mypage với những lần xem trước để biết có gì mới. Không dùng AI."""

import hashlib
import re
import unicodedata

# Những dòng lần nào mở cũng khác, không phải tin mới
_VOLATILE = re.compile(
    r"(前回|最終|直近).{0,4}(ログイン|アクセス)|ログイン日時|現在時刻|\d{1,2}:\d{2}\s*現在"
    r"|(あと|残り)\s*\d+\s*(日|時間|分)"
)
_ONLY_CLOCK = re.compile(r"[\d\s:/.\-年月日時分秒()月火水木金土曜]*\d{1,2}:\d{2}:\d{2}[\s\d]*")
MAX_KNOWN = 3000


def plain_lines(text: str) -> list[str]:
    """Mọi dòng có chữ, bỏ khác biệt về khoảng trắng và chữ toàn giác."""
    lines = (" ".join(unicodedata.normalize("NFKC", raw).split()) for raw in text.splitlines())
    return [line for line in lines if line]


def clean_lines(text: str) -> list[str]:
    """Các dòng khác nhau của trang. Chỉ dùng để so hai lần đọc, không dùng cho chữ gửi AI."""
    return [
        line
        for line in dict.fromkeys(plain_lines(text))
        if not _VOLATILE.search(line) and not _ONLY_CLOCK.fullmatch(line)
    ]


def fingerprint(text: str) -> str:
    """Hai lần đọc cho cùng giá trị nghĩa là nội dung không đổi."""
    return hashlib.sha256("\n".join(sorted(clean_lines(text))).encode("utf-8")).hexdigest()


def new_lines(known: list[str], text: str) -> list[str]:
    """Dòng chưa từng thấy ở những lần xem trước."""
    seen = set(known)
    return [line for line in clean_lines(text) if line not in seen]
