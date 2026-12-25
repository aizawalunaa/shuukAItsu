"""Sao lưu cơ sở dữ liệu. Không có mật khẩu (nằm trong Credential Manager) và cookie."""

import contextlib
import re
import sqlite3
from datetime import datetime
from pathlib import Path

KEEP = 14
_NAME = re.compile(r"shuukatsu-\d{8}-\d{6}\.db")  # file khác trong thư mục thì để yên


def folder(db: Path) -> Path:
    return db.parent / "backups"


def existing(db: Path) -> list[Path]:
    """Mới nhất đứng đầu. Tên file có ngày giờ nên xếp theo tên là đủ."""
    found = (p for p in folder(db).glob("*.db") if _NAME.fullmatch(p.name))
    return sorted(found, key=lambda p: p.name, reverse=True)


def _open(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)


def is_good(path: Path) -> bool:
    """File đọc được, không hỏng và đúng là dữ liệu của app này."""
    try:
        with contextlib.closing(_open(path)) as db:
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master")}
            return (
                db.execute("PRAGMA quick_check").fetchone()[0] == "ok"
                and {"accounts", "summaries", "events", "settings"} <= tables
            )
    except sqlite3.OperationalError as error:
        if "locked" in str(error):  # đang bận chứ không phải hỏng
            raise
        return False
    except sqlite3.DatabaseError:
        return False


def setting(db: Path, key: str) -> str | None:
    """Đọc một cài đặt khi chưa mở dữ liệu: chưa đặt thì "", không đọc được file nào thì None.

    File chính hỏng thì lấy ở bản sao lưu mới nhất còn đọc được.
    """
    for path in (db, *existing(db)):
        with contextlib.suppress(sqlite3.Error), contextlib.closing(_open(path)) as opened:
            row = opened.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            return row[0] if row else ""
    return None


def copy(source: Path, target: Path) -> None:
    """Chép qua API của SQLite nên an toàn cả khi app đang mở. Chỉ thay file đích khi đã xong."""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(f"{target.name}.tmp")
    partial.unlink(missing_ok=True)
    try:
        with (
            contextlib.closing(_open(source)) as old,
            contextlib.closing(sqlite3.connect(partial)) as new,
        ):
            old.backup(new)
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)


def make(db: Path, moment: datetime | None = None) -> Path:
    """Thêm một bản vào thư mục backups, giữ lại KEEP bản mới nhất."""
    target = folder(db) / f"shuukatsu-{moment or datetime.now():%Y%m%d-%H%M%S}.db"
    copy(db, target)
    for old in existing(db)[KEEP:]:
        old.unlink(missing_ok=True)
    return target


def daily(db: Path, moment: datetime | None = None) -> Path | None:
    """Mỗi ngày một bản, vào lần mở app đầu tiên trong ngày."""
    moment = moment or datetime.now()
    if any(p.name.startswith(f"shuukatsu-{moment:%Y%m%d}") for p in existing(db)):
        return None
    return make(db, moment)


def when(path: Path) -> str:
    """Ngày giờ của một bản trong thư mục backups, để hiện cho người dùng."""
    stamp = path.stem.removeprefix("shuukatsu-")
    return datetime.strptime(stamp, "%Y%m%d-%H%M%S").strftime("%d/%m/%Y %H:%M")
