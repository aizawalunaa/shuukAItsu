"""Lỗi không lường trước: đưa vào chẩn đoán, và báo cho người dùng qua `listener`."""

import contextlib
import sys
import threading
import traceback
from collections.abc import Callable
from pathlib import Path

from . import diagnostics
from .diagnostics import Code, Kind

listener: Callable[[str], None] | None = None  # cửa sổ chính gắn vào, có thể bị gọi từ luồng khác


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
    if error is not None:  # lỗi ở luồng khác có thể tới đây mà chưa gắn vị trí
        error = error.with_traceback(trace)
    diagnostics.record(Kind.ERROR, Code.UNHANDLED, error=error)
    if listener:
        with contextlib.suppress(RuntimeError):  # cửa sổ đã đóng
            listener(describe(kind, trace))


def _on_qt_message(kind, _context, message: str) -> None:
    """Chỉ ghi là Qt có lỗi. Lời báo của Qt có thể kèm địa chỉ trang nên không ghi."""
    from PySide6.QtCore import QtMsgType

    if kind == QtMsgType.QtFatalMsg:  # Qt tắt app ngay sau khi hàm này trả về
        diagnostics.record(Kind.CRASH, Code.QT_FATAL)
    elif kind == QtMsgType.QtCriticalMsg:
        diagnostics.record(Kind.ERROR, Code.QT_CRITICAL)
    if sys.stderr:  # như Qt vẫn làm khi không có hàm này. pythonw thì không có console
        with contextlib.suppress(OSError, ValueError):
            sys.stderr.write(f"{message}\n")


def watch() -> None:
    """Bắt mọi lỗi không ai xử lý: Python ở mọi luồng, kể cả trong slot của Qt, và lỗi của Qt."""
    from PySide6.QtCore import qInstallMessageHandler

    sys.excepthook = hook
    threading.excepthook = lambda args: hook(args.exc_type, args.exc_value, args.exc_traceback)
    qInstallMessageHandler(_on_qt_message)
