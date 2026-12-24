"""Lọc mật khẩu, login ID, token khỏi text trước khi gửi cho AI."""

import re
import unicodedata
from urllib.parse import urlsplit

HIDDEN = "[đã ẩn]"
_URL = re.compile(r"https?://[^\s<>\"'）」』、。]+")
_TOKEN = re.compile(
    r"\b([\w-]*(?:token|session|sessid|csrf|password|cookie)[\w-]*)(\s*[=:：]\s*)[^\s&;,]{6,}", re.I
)


def strip_url(url: str) -> str:
    """Bỏ query và fragment, nơi hay có mã cá nhân."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return HIDDEN
    return f"{parts.scheme}://{parts.hostname or ''}{parts.path}"


# Số site cấp riêng cho từng người, app không biết trước nên nhận theo nhãn. Không động vào ngày
_NUMBER = re.compile(
    r"((?:受験|受検|受付|会員|応募者?|エントリー|登録|学籍)(?:者)?(?:番号|No\.?|ID)|(?:マイページ|ログイン|ユーザー?)ID)"
    r"(\s*[:：は]?\s*)(?!20\d\d[-/.年])(?=[A-Za-z-]*\d)[A-Za-z0-9-]{4,}",
    re.I,
)
_DASHES = "-‐‑‒–—―−－ー"


def _half_kana() -> dict[str, str]:
    """ア -> ｱ, ダ -> ﾀﾞ."""
    plain = [chr(code) for code in range(0xFF66, 0xFF9E)]
    found = {unicodedata.normalize("NFKC", c): c for c in plain}
    for mark in "ﾞﾟ":
        for c in plain:
            if len(voiced := unicodedata.normalize("NFKC", c + mark)) == 1:
                found[voiced] = c + mark
    return found


_HALF = _half_kana()
SPLIT_FROM = 6  # chuỗi ngắn hơn thì không cho chen dấu cách, để khỏi che nhầm chữ khác


def _any_form(c: str) -> str:
    if c == " ":
        return "[ \\u00a0\\u3000]"
    if c in _DASHES and c != "ー":
        return f"[{_DASHES}]"
    if "!" <= c <= "~":
        return f"[{re.escape(c)}{chr(ord(c) + 0xFEE0)}]"
    forms = [c]
    if "ァ" <= c <= "ヶ":
        forms.append(chr(ord(c) - 0x60))  # hiragana
    if c in _HALF:
        forms.append(_HALF[c])
    return f"(?:{'|'.join(forms)})" if len(forms) > 1 else re.escape(c)


def _either_width(value: str) -> str:
    """Regex khớp cả chữ nửa giác lẫn toàn giác: site Nhật có thể hiện ID là ＡＢ１２.

    Chuỗi có katakana thì khớp cả hiragana và kana nửa giác, dấu gạch thì khớp mọi loại gạch.

    Chuỗi dài thì khớp cả khi có dấu cách chen giữa: hồ sơ ghi tên viết liền, trang hiện tách ra.
    """
    gap = "[ \\u00a0\\u3000]?" if len(value) >= SPLIT_FROM else ""
    return gap.join(map(_any_form, unicodedata.normalize("NFKC", value)))


def redact(text: str, secrets: list[str]) -> str:
    text = _URL.sub(lambda m: strip_url(m.group()), text)
    for value in sorted({s.strip() for s in secrets if s and s.strip()}, key=len, reverse=True):
        text = re.sub(_either_width(value), HIDDEN, text, flags=re.I)
    text = _NUMBER.sub(rf"\1\2{HIDDEN}", text)
    return _TOKEN.sub(rf"\1\2{HIDDEN}", text)
