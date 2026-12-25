"""Khi app tắt đột ngột: để lại dấu vết, và lần sau hỏi có mở an toàn không.

Phần vẽ bằng GPU của QtWebEngine chạy chung tiến trình với app, nên driver hỏng là cả app tắt, không
kịp báo gì. Chế độ an toàn vẽ mọi thứ bằng phần mềm, không đụng tới driver.

Dấu vết chỉ là một file trống. Trước đây faulthandler còn ghi vị trí lỗi tầng thấp, nhưng nó ghi
thẳng đường dẫn có tên user Windows ra đĩa, không cho lọc, nên đã bỏ.
"""

import contextlib
import os
from pathlib import Path

from .paths import data_dir

SAFE_MODE = "--safe-mode"
_FLAGS = "QTWEBENGINE_CHROMIUM_FLAGS"


def _marker() -> Path:
    return data_dir() / "running"


def draw_without_gpu() -> None:
    """Phải gọi trước khi tạo khung web đầu tiên."""
    os.environ[_FLAGS] = f"{os.environ.get(_FLAGS, '')} --disable-gpu".strip()
    os.environ["QT_QUICK_BACKEND"] = "software"


def begin() -> bool:
    """Gọi sau khi đã giữ khóa app.lock. True nếu lần trước app tắt đột ngột."""
    crashed = _marker().exists()
    with contextlib.suppress(OSError):  # không ghi được thì vẫn phải dùng được app
        _marker().touch()
    return crashed


def end() -> None:
    """App tắt bình thường, hoặc Windows đang tắt máy."""
    with contextlib.suppress(OSError):
        _marker().unlink(missing_ok=True)
