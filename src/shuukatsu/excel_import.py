"""Đọc danh sách tài khoản từ Excel. Mật khẩu đi thẳng vào keyring, không in, không ghi file."""

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from . import vault
from .store import Store

# Chữ "ID" đứng riêng, kể cả dính vào chữ Nhật (ログインID), chỗ mà \b không tách được
_ID = r"(?<![a-z])id(?![a-z])"
# (mục, tên hiện cho người dùng, các mẫu để đoán cột, mẫu chắc hơn đứng trước). Thứ tự này cũng là
# thứ tự đoán. マイページID và 会社ID không phải URL hay tên công ty.
_COLUMNS = (
    ("password", "Mật khẩu", (r"pass|mật khẩu|^mk$|パスワード|(?<![a-z/])pw(?![a-z])",)),
    ("url", "URL mypage", (r"url", rf"^(?!.*{_ID}).*(mypage|マイページ|link|web)")),
    (
        "name",
        "Tên công ty",
        (rf"^(?!.*{_ID})(.*(cty|công ty|company|会社|企業)|tên(?! đăng nhập))",),
    ),
    (
        "login_id",
        "Login ID",
        (r"login|ログイン|đăng nhập", r"account|^acc|アカウント|user|ユーザー|tài khoản|^tk$", _ID),
    ),
)
FIELDS = {name: label for name, label, _ in _COLUMNS}


@dataclass
class Row:
    name: str
    url: str
    login_id: str = field(repr=False)
    password: str = field(repr=False)


@dataclass
class Result:
    added: int = 0
    updated: int = 0
    without_url: list[str] = field(default_factory=list)
    skipped_rows: list[int] = field(default_factory=list)


def _text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def _load(path: Path | str):
    import openpyxl  # nặng, chỉ nạp khi thật sự import, để app mở nhanh hơn

    return openpyxl.load_workbook(path)


def read_headers(path: Path | str) -> list[str]:
    book = _load(path)
    try:
        return [_text(cell.value) for cell in book.worksheets[0][1]]
    finally:
        book.close()


def guess_mapping(headers: list[str]) -> dict[str, int]:
    """Đoán cột theo tên. Người dùng xác nhận lại trước khi import."""
    # ＩＤ, ﾛｸﾞｲﾝ thành chữ thường gặp, user_id thành user id
    plain = [unicodedata.normalize("NFKC", header).replace("_", " ") for header in headers]
    mapping: dict[str, int] = {}
    for name, _, patterns in _COLUMNS:
        found = (
            i
            for pattern in patterns
            for i, header in enumerate(plain)
            if i not in mapping.values() and re.search(pattern, header, re.I)
        )
        if (column := next(found, None)) is not None:
            mapping[name] = column
    return mapping


def read_rows(path: Path | str, mapping: dict[str, int]) -> tuple[list[Row], list[int]]:
    """Trả về các dòng dùng được và số thứ tự các dòng bị bỏ (có dữ liệu mà thiếu tên công ty)."""
    book = _load(path)
    rows, skipped = [], []
    for number, cells in enumerate(book.worksheets[0].iter_rows(min_row=2), start=2):
        values = {name: _text(cells[i].value) for name, i in mapping.items()}
        if not any(values.values()):
            continue
        if not values.get("name"):
            skipped.append(number)
            continue
        # URL có thể là chữ trong ô, hoặc hyperlink gắn sau một dòng chữ khác
        found = re.search(r"https?://\S+", values.get("url", ""))
        url = found.group() if found else ""
        if not url and "url" in mapping and cells[mapping["url"]].hyperlink:
            url = cells[mapping["url"]].hyperlink.target or ""
        if not url.startswith(("http://", "https://")):
            url = ""
        rows.append(
            Row(values["name"], url, values.get("login_id", ""), values.get("password", ""))
        )
    book.close()
    return rows, skipped


def import_accounts(store: Store, path: Path | str, mapping: dict[str, int]) -> Result:
    """Thêm hoặc cập nhật theo tên công ty. Ô trống trong Excel không xóa dữ liệu đã có."""
    rows, skipped = read_rows(path, mapping)
    result = Result(skipped_rows=skipped)
    for row in rows:
        old = store.find(row.name)
        if old:
            account_id = old.id
            changes = {k: v for k, v in (("url", row.url), ("login_id", row.login_id)) if v}
            if changes:
                store.update(account_id, **changes)
            result.updated += 1
        else:
            account_id = store.add(row.name, row.url, row.login_id)
            result.added += 1
        if row.password:
            if vault.get_password(account_id) != row.password:
                store.update(account_id, login_fails=0)
            vault.set_password(account_id, row.password)
        if not store.account(account_id).url:
            result.without_url.append(row.name)
    return result
