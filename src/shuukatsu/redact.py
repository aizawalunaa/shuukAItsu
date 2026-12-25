"""Lọc mật khẩu, login ID, token khỏi text trước khi gửi cho AI."""

import re
import unicodedata
from urllib.parse import urlsplit

HIDDEN = "[đã ẩn]"
_URL = re.compile(r"https?://[^\s<>\"'）」』、。]+", re.I)
# Địa chỉ viết không có https://
_BARE_URL = re.compile(
    r"(?<![a-z0-9.-])((?:[a-z0-9-]{1,63}\.){1,8}[a-z]{2,20}(?::\d+)?/[^\s<>\"'）」』、。?#]*)[?#][^\s<>\"'）」』、。]*",
    re.I,
)
_TOKEN = re.compile(
    r"(?<![\w-])([\w-]{0,60}?(?:token|session|sessid|csrf|password|cookie)[\w-]{0,60})"
    r"([\"']?\s*[=:：]\s*[\"']?)[^\s&;,\"']{6,}",
    re.I,
)
# Mã nằm ngay trong đường dẫn: đoạn rất dài, hoặc đoạn đứng sau /reset/, /verify/...
_LONG_CODE = re.compile(r"(?<=/)(?=[^/]*\d)(?=[^/]*[A-Za-z])[\w.~%+=-]{24,}(?=/|$)")
_AFTER_RESET = re.compile(
    r"(/[\w-]*(?:reset|passw|verif|confirm|activat|token|invit|onetime|auth)[\w-]*/)"
    r"(?=[^/]*\d)[^/]{6,}",
    re.I,
)
# Ký tự không nhìn thấy, chen vào giữa thì chuỗi không còn khớp với giá trị cần che
_INVISIBLE = re.compile("[\u00ad\u200b-\u200f\u2060\ufeff]")

# Mật khẩu, mã xác minh ghi trong thư: app không biết trước giá trị, nên nhận theo nhãn đứng trước
_SECRET_NAME = (
    r"(?:パスワード|ﾊﾟｽﾜｰﾄﾞ|パスコード|暗証番号|合言葉"
    r"|(?:認証|確認|検証|本人確認|セキュリティ|アクセス|ログイン|招待|ワンタイム)(?:コード|番号|キー)"
    r"|password|passcode|mật khẩu|mã xác (?:minh|nhận))"
)
_SHORT_NAME = r"(?<![A-Za-z])(?:PW|PWD|PASS|passwd|OTP)(?![A-Za-z])"
_NOTE = r"(?:\s?[(（][^)）\n]{0,20}[)）])?"  # パスワード（初回のみ）：
_OPEN = r"\s{0,5}[「『【\[\"'*]{0,3}"
# Không phải mật khẩu: link, ngày, giờ, và quy định kiểu "8-16文字"
_VALUE = (
    r"(?!https?:|20\d\d(?:年|[-/.]\d{1,2}(?![A-Za-z\d]))|\d{1,2}[:：]\d\d(?![A-Za-z\d])"
    r"|[\d~〜～-]{1,9}(?:[年月日円件分時卒名個]|\s?(?:文字|桁)))"
)
_DIGIT = r"(?=[!-~！-～]{0,60}\d)"
_CHARS = r"(?:(?!<)[!-~！-～]){4,}"
_SECRETS = [
    re.compile(rf"({_SECRET_NAME}{_NOTE}\s{{0,5}}[:：=＝]{_OPEN}){_VALUE}{_CHARS}", re.I),
    re.compile(
        rf"((?:{_SECRET_NAME}|{_SHORT_NAME}){_NOTE}\s{{0,5}}(?:は|が|is|là|[:：=＝→|]|(?![:：=＝])){_OPEN})"
        rf"{_VALUE}{_DIGIT}{_CHARS}",
        re.I,
    ),
    # "ID：abc123" đứng riêng. ミーティングID thì để nguyên, đó là thông tin buổi họp
    re.compile(
        rf"((?<![A-Za-zァ-ヶー一-龠_-])ID{_NOTE}\s{{0,5}}[:：=＝]{_OPEN})"
        rf"{_VALUE}{_DIGIT}{_CHARS}",
        re.I,
    ),
]


def strip_url(url: str) -> str:
    """Bỏ query và fragment, nơi hay có mã cá nhân, và mã nằm trong đường dẫn."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return HIDDEN
    path = _AFTER_RESET.sub(rf"\1{HIDDEN}", _LONG_CODE.sub(HIDDEN, parts.path))
    return f"{parts.scheme}://{parts.hostname or ''}{path}"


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

    Chuỗi dài thì khớp cả khi có dấu cách, xuống dòng chen giữa: hồ sơ ghi tên viết liền, trang hiện
    tách ra.
    """
    gap = r"\s?" if len(value) >= SPLIT_FROM else ""
    return gap.join(map(_any_form, unicodedata.normalize("NFKC", value)))


def redact(text: str, secrets: list[str]) -> str:
    text = _INVISIBLE.sub("", text)
    text = _URL.sub(lambda m: strip_url(m.group()), text)
    text = _BARE_URL.sub(r"\1", text)
    for value in sorted({s.strip() for s in secrets if s and s.strip()}, key=len, reverse=True):
        text = re.sub(_either_width(value), HIDDEN, text, flags=re.I)
    text = _NUMBER.sub(rf"\1\2{HIDDEN}", text)
    for pattern in _SECRETS:
        text = pattern.sub(rf"\1{HIDDEN}", text)
    return _TOKEN.sub(rf"\1\2{HIDDEN}", text)
