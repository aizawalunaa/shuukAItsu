"""Hộp thư của mypage: tìm thư app chưa đọc. Phần dò trang nằm ở mailbox.js, không phụ thuộc Qt."""

import hashlib
import json
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from .ai import Page
from .news import plain_lines

MAX_MAILS = 10  # số thư mở trong một lần cập nhật


@dataclass(frozen=True)
class Mail:
    label: str
    date: str  # đúng như trang ghi
    url: str = ""  # trống là phải bấm mới mở được
    blocked: bool = False  # link giống một thao tác nên app không mở
    nth: int = 0  # thứ tự trên trang trong số các thư cùng tên, cùng ngày
    key: str = ""

    def title(self) -> str:
        return f"{self.date}: {self.label}"


@dataclass
class Reading:
    """Kết quả một lần đọc hộp thư."""

    pages: list[Page] = field(default_factory=list)  # trang danh sách, rồi từng thư
    opened: list[Mail] = field(default_factory=list)
    done: list[str] = field(default_factory=list)  # khóa của các thư lần sau không cần xem nữa
    notes: list[str] = field(default_factory=list)  # chỗ chưa trọn vẹn, để báo người dùng


@cache
def _script() -> str:
    text = (Path(__file__).parent / "mailbox.js").read_text(encoding="utf-8")
    return text[text.index("(function (request)") :].rstrip()


def script(action: str, **fields: object) -> str:
    # Trả về JSON vì PySide không chuyển object JavaScript thành dict
    return f"JSON.stringify({_script()}({json.dumps({'action': action, **fields})}))"


def read_list(items: list[dict]) -> list[Mail]:
    """Danh sách thư, mới nhất ở trên như trang hiện.

    Khóa là hash của tiêu đề và ngày, không dùng URL vì URL hay chứa mã phiên. Thư trùng cả hai thì
    đếm từ dưới lên, để thư mới thêm ở trên không làm đổi khóa của thư cũ.
    """
    names = [(str(i["label"]), str(i["date"])) for i in items]
    left, seen, mails = Counter(names), Counter(), []
    for item, name in zip(items, names, strict=True):
        text = unicodedata.normalize("NFKC", "\n".join(name)).casefold()
        key = hashlib.sha256(f"{text}\n{left[name]}".encode()).hexdigest()[:24]
        mails.append(Mail(*name, str(item["url"]), bool(item["blocked"]), seen[name], key))
        left[name] -= 1
        seen[name] += 1
    return mails


def choose(mails: list[Mail], known: set[str]) -> tuple[list[Mail], list[Mail]]:
    """(thư sẽ mở, thư còn lại chưa biết)."""
    fresh = [m for m in mails if m.key not in known]
    to_open = [m for m in fresh if not m.blocked][:MAX_MAILS]
    return to_open, [m for m in fresh if m not in to_open]


def mail_page(mail: Mail, page: Page, listing: Page) -> Page:
    """Bỏ menu, tức là các dòng ở trước và sau thư mà trang danh sách cũng có.

    Trong thư thì không bỏ dòng nào, kể cả dòng lặp: nhiều khóa cùng ghi "場所：本社ビル", mất một
    dòng là AI ghép nhầm nơi, nhầm hạn. Dòng có số thì luôn giữ, vì có thể là hạn chót.
    """
    shared = set(plain_lines(listing.text))
    lines = plain_lines(page.text)
    own = [i for i, line in enumerate(lines) if line not in shared]
    first, last = (own[0], own[-1]) if own else (len(lines), -1)
    kept = [
        line for i, line in enumerate(lines) if first <= i <= last or any(c.isdigit() for c in line)
    ]
    return Page(mail.label, page.url, "\n".join(kept), "thu", mail.date, mail.key)
