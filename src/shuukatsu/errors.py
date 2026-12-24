"""Lỗi không lường trước: ghi lại, và báo cho người dùng qua `listener`."""

import contextlib
import re
import sys
import traceback
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from .paths import data_dir

MAX_LOG = 1_000_000
listener: Callable[[str], None] | None = None  # cửa sổ chính gắn vào, có thể bị gọi từ luồng khác
_last = ""


def log_dir() -> Path:
    """Chỉ có log, để người dùng gửi cả thư mục mà không kèm dữ liệu nào."""
    path = data_dir() / "logs"
    path.mkdir(exist_ok=True)
    return path


def log_path() -> Path:
    return log_dir() / "error.log"


def rotate(path: Path) -> None:
    """Quá cỡ thì đổi tên thành bản cũ, chỉ giữ một bản cũ."""
    if path.exists() and path.stat().st_size > MAX_LOG:
        path.replace(path.with_name(f"{path.stem}-cu.log"))


def hide_home(text: str) -> str:
    """Bỏ tên user Windows khỏi đường dẫn."""
    return re.sub(re.escape(str(Path.home())), lambda _: "~", text, flags=re.I)


def log_crash(kind, _error, trace) -> None:
    """Ghi loại lỗi và vị trí trong code. Không ghi nội dung lỗi: có thể kèm dữ liệu cá nhân."""
    global _last
    frames = "".join(f"  {f.filename}:{f.lineno} {f.name}\n" for f in traceback.extract_tb(trace))
    entry = hide_home(f"{kind.__name__}\n{frames}")
    if entry == _last:
        return  # cùng một lỗi lặp lại, vd lỗi khi vẽ, không ghi đầy đĩa
    _last = entry
    with contextlib.suppress(OSError):
        path = log_path()
        rotate(path)
        with path.open("a", encoding="utf-8") as log:
            log.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {entry}")


def describe(kind, trace) -> str:
    """Loại lỗi và dòng code gần nhất của app, đủ để báo lại mà không lộ dữ liệu."""
    ours = [f for f in traceback.extract_tb(trace) if "shuukatsu" in Path(f.filename).parts]
    where = f", {Path(ours[-1].filename).name} dòng {ours[-1].lineno}" if ours else ""
    return f"{kind.__name__}{where}"


def hook(kind, error, trace) -> None:
    """Dùng làm sys.excepthook."""
    if not issubclass(kind, Exception):
        sys.__excepthook__(kind, error, trace)
        return
    log_crash(kind, error, trace)
    if listener:
        with contextlib.suppress(RuntimeError):  # cửa sổ đã đóng
            listener(describe(kind, trace))
