"""Khi app tắt đột ngột: để lại dấu vết, và lần sau hỏi có mở an toàn không.

Phần vẽ bằng GPU của QtWebEngine chạy chung tiến trình với app, nên driver hỏng là cả app tắt, không
kịp báo gì. Chế độ an toàn vẽ mọi thứ bằng phần mềm, không đụng tới driver.
"""

import contextlib
import faulthandler
import os
import platform
from datetime import datetime
from pathlib import Path

from . import errors
from .paths import data_dir

SAFE_MODE = "--safe-mode"
_FLAGS = "QTWEBENGINE_CHROMIUM_FLAGS"
_file = None  # faulthandler giữ số hiệu file, nên file phải mở suốt


def _marker() -> Path:
    return data_dir() / "running"


def crash_log() -> Path:
    return errors.log_dir() / "crash.log"


def draw_without_gpu() -> None:
    """Phải gọi trước khi tạo khung web đầu tiên."""
    os.environ[_FLAGS] = f"{os.environ.get(_FLAGS, '')} --disable-gpu".strip()
    os.environ["QT_QUICK_BACKEND"] = "software"


def _hide_home(path: Path) -> None:
    """Đường dẫn trong log có tên user Windows. faulthandler không cho lọc lúc ghi."""
    text = path.read_text(encoding="utf-8", errors="replace")
    path.write_text(errors.hide_home(text), encoding="utf-8")


def begin() -> bool:
    """Gọi sau khi đã giữ khóa app.lock. True nếu lần trước app tắt đột ngột."""
    global _file
    crashed = _marker().exists()
    with contextlib.suppress(OSError):  # không ghi được log thì vẫn phải dùng được app
        _marker().touch()
        path = crash_log()
        if path.exists():
            _hide_home(path)
            errors.rotate(path)
        _file = path.open("a", encoding="utf-8")
        system = f"{platform.system()} {platform.version()}"
        _file.write(f"--- {datetime.now():%Y-%m-%d %H:%M:%S} mở app, {system}\n")
        _file.flush()
        faulthandler.enable(_file)
    return crashed


def end() -> None:
    """App tắt bình thường, hoặc Windows đang tắt máy."""
    global _file
    with contextlib.suppress(OSError):
        _marker().unlink(missing_ok=True)
    if _file is not None:
        faulthandler.disable()
        _file.close()
        _file = None
