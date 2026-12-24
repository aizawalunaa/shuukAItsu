"""Điểm vào của app."""

import sqlite3
import sys
import threading
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QLockFile
from PySide6.QtWidgets import QApplication, QMessageBox

from . import backup, errors, moving, recovery
from .i18n import t
from .paths import DB_NAME, data_dir, move_old_data
from .store import Store
from .ui import language, shell_palette, theme
from .ui.shell_window import ShellWindow

OLD_LOOK = "--cu"  # giao diện Qt cũ, còn giữ để dùng khi vỏ mới hỏng


def _ask_restore(copy: Path) -> bool:
    answer = QMessageBox.question(
        None,
        "shuukatsu",
        f"File dữ liệu của app bị hỏng. Khôi phục từ bản sao lưu lúc {backup.when(copy)}?\n"
        "File hỏng được giữ lại, không bị xóa.",
    )
    return answer == QMessageBox.StandardButton.Yes


def open_store(db: Path, ask=_ask_restore) -> Store:
    """Mở dữ liệu và sao lưu bản của ngày hôm nay. File hỏng thì đề nghị khôi phục."""
    if db.exists() and not backup.is_good(db):
        copy = next((c for c in backup.existing(db) if backup.is_good(c)), None)
        if copy and ask(copy):
            db.replace(db.with_name(f"hong-{datetime.now():%Y%m%d-%H%M%S}.db"))
            backup.copy(copy, db)
            store = Store(db)
            store.after_restore({}, [])
            return store
    elif db.exists():
        try:
            backup.daily(db)  # trước khi mở, vì mở có thể thêm bảng, cột
        except (OSError, sqlite3.Error) as error:  # không sao lưu được vẫn phải dùng được app
            errors.log_crash(type(error), error, error.__traceback__)
    return Store(db)


def _ask_safe_mode() -> bool:
    answer = QMessageBox.question(
        None,
        "shuukatsu",
        t(
            "Lần trước app bị tắt đột ngột. Mở ở chế độ an toàn, không dùng card đồ họa?\n"
            "App vẫn đủ chức năng, chỉ cuộn trang kém mượt hơn. Nếu chỉ do máy mất điện thì chọn "
            "Không."
        ),
    )
    return answer == QMessageBox.StandardButton.Yes


def make_window(store: Store, new_look: bool):
    if new_look:
        return ShellWindow(store)
    from .ui.main_window import MainWindow  # ít dùng, nên không nạp lúc mở bình thường

    return MainWindow(store)


def main() -> int:
    sys.excepthook = errors.hook
    threading.excepthook = lambda args: errors.hook(
        args.exc_type, args.exc_value, args.exc_traceback
    )
    app = QApplication(sys.argv)
    app.setApplicationName("shuukatsu")
    new_look = OLD_LOOK not in sys.argv
    if new_look:
        theme.use_look(*shell_palette.palettes(), shell_palette.FONTS, shell_palette.dialogs)
    theme.apply(app)
    move_old_data()
    # Hai cửa sổ app dùng chung một thư mục cookie sẽ làm hỏng cookie
    lock = QLockFile(str(data_dir() / "app.lock"))
    if not lock.tryLock(100):
        QMessageBox.information(None, "shuukatsu", "App đang mở rồi.")
        return 1
    crashed = recovery.begin()
    app.commitDataRequest.connect(lambda _session: recovery.end())  # Windows đang tắt máy
    try:
        store = open_store(data_dir() / DB_NAME)
        moving.settle(store)
        theme.choose(app, store.get_setting("theme"))
        if new_look:  # giao diện cũ chỉ có tiếng Việt
            language.choose(app, store.get_setting(language.SETTING))
        safe = recovery.SAFE_MODE in sys.argv or (crashed and _ask_safe_mode())
        if safe:
            recovery.draw_without_gpu()
        window = make_window(store, new_look)
        if safe:
            window.setWindowTitle(t("shuukatsu (chế độ an toàn)"))
        window.show()
    except Exception as error:  # chạy bằng pythonw thì không có console để thấy lỗi
        errors.log_crash(type(error), error, error.__traceback__)
        recovery.end()  # đã báo và đã ghi lại, không phải tắt đột ngột
        QMessageBox.critical(
            None,
            "shuukatsu",
            f"App không mở được ({type(error).__name__}).\nChi tiết: {errors.log_path()}",
        )
        return 1
    errors.listener = window.crashed.emit
    code = app.exec()
    errors.listener = None
    store.close()
    recovery.end()
    return code


if __name__ == "__main__":
    sys.exit(main())
