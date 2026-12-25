"""Đổi ngôn ngữ của phần Qt: nút có sẵn của hộp thoại (OK, Cancel, Yes, No) và lịch chọn ngày."""

from pathlib import Path

from PySide6.QtCore import QCoreApplication, QLocale, QTranslator

from .. import backup, i18n
from ..i18n import SETTING, t
from ..store import Store

# Chữ Qt dùng cho các nút có sẵn -> chữ gốc của app
BUTTONS = {
    "OK": "OK",
    "Cancel": "Hủy",
    "&Yes": "Có",
    "&No": "Không",
    "Close": "Đóng",
    "Save": "Lưu",
    "Open": "Mở",
    "&Undo": "Hoàn tác",
    "&Redo": "Làm lại",
    "Cu&t": "Cắt",
    "&Copy": "Sao chép",
    "&Paste": "Dán",
    "Delete": "Xóa",
    "Select All": "Chọn tất cả",
}
_LOCALES = {
    "vi": QLocale.Language.Vietnamese,
    "en": QLocale.Language.English,
    "ja": QLocale.Language.Japanese,
}


class _Words(QTranslator):
    def isEmpty(self) -> bool:
        return False

    def translate(self, _context, source, _about=None, _n=-1):
        word = BUTTONS.get(source)
        return t(word) if word else None  # None: Qt dùng chữ gốc của nó


_words: _Words | None = None


def before_store(db: Path) -> str:
    """Ngôn ngữ cho các hộp thoại hiện ra trước khi mở dữ liệu, cùng cách chọn với `settle`."""
    saved = backup.setting(db, SETTING)
    if saved is None:
        return i18n.closest(QLocale.system().uiLanguages())
    return saved or i18n.SOURCE


def settle(store: Store, is_new: bool) -> str:
    """Ngôn ngữ để mở app. Chưa chọn thì quyết một lần rồi lưu, đổi được trong Cài đặt.

    Người mới thì theo Windows. Người đang dùng thì giữ tiếng Việt như trước giờ, không tự đổi.
    """
    if not store.get_setting(SETTING):
        name = i18n.closest(QLocale.system().uiLanguages()) if is_new else i18n.SOURCE
        store.set_setting(SETTING, name)
    return store.get_setting(SETTING)


def choose(app: QCoreApplication, name: str) -> None:
    global _words
    i18n.choose(name)
    QLocale.setDefault(QLocale(_LOCALES[i18n.language()]))
    if _words is not None:
        app.removeTranslator(_words)
    _words = _Words()
    app.installTranslator(_words)


def reset(app: QCoreApplication) -> None:
    """Về như lúc chưa chọn gì. Test dùng để không ảnh hưởng tới test sau."""
    global _words
    i18n.choose(i18n.SOURCE)
    if _words is not None:
        app.removeTranslator(_words)
        _words = None
    QLocale.setDefault(QLocale.system())
