"""Khung HTML của trang đầu, hộp thư, một thư và chỗ đọc hỏng (lost) ở lần cập nhật gần nhất,
và mẫu form đăng ký người dùng lưu.

Nằm trong ~/.shuukatsu/scan.

Dùng để sửa app khi một mypage bị đọc sai. Chỉ nằm trên máy, không gửi đi đâu. Đã lọc ID và mật khẩu
nhưng còn tên người dùng và nội dung trang.
"""

import contextlib
import re
from functools import cache
from pathlib import Path

from .paths import data_dir
from .redact import redact, strip_url


@cache
def script() -> str:
    text = (Path(__file__).parent / "outline.js").read_text(encoding="utf-8")
    return text[text.index("(function ()") :].rstrip()


def save(account_id: int, name: str, html: str, secrets: list[str]) -> None:
    folder = data_dir() / "scan"
    with contextlib.suppress(OSError):  # thiếu file này thì app vẫn chạy bình thường
        folder.mkdir(exist_ok=True)
        path = folder / f"{account_id}-{name}.html"
        path.write_text(redact(html, secrets), encoding="utf-8")


MAX_FORMS = 30  # có form đổi vài chữ ở mỗi lần mở, nên lần nào cũng thành một mẫu mới


def count_forms(account_id: int) -> int:
    return len(list((data_dir() / "scan").glob(f"{account_id}-form-*.html")))


def hide_links(html: str, words: list[str]) -> str:
    """SNAR hiện trường, khoa đã chọn thành link. Danh sách lựa chọn thì giữ nguyên để đọc."""
    for word in words:
        html = re.sub(rf"(<a [^>]*>\s*){re.escape(word)}[^<]*", r"\1*", html)
    return html


def save_form(account_id: int, url: str, html: str, secrets: list[str]) -> int:
    """Lưu mẫu form đăng ký, mỗi bước một file. Trả về số thứ tự."""
    folder = data_dir() / "scan"
    folder.mkdir(exist_ok=True)
    text = f"<!-- {strip_url(url)} -->\n{redact(html, secrets)}"
    number = 1
    # Nhiều site giữ nguyên địa chỉ qua các bước, nên so nội dung chứ không so địa chỉ
    while (path := folder / f"{account_id}-form-{number}.html").exists():
        if path.read_text(encoding="utf-8") == text:
            return number
        if number == MAX_FORMS:
            break  # ghi đè mẫu cuối
        number += 1
    path.write_text(text, encoding="utf-8")
    return number


def forget(account_id: int) -> None:
    for path in (data_dir() / "scan").glob(f"{account_id}-*.html"):
        path.unlink(missing_ok=True)
