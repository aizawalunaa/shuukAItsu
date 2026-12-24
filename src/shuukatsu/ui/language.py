"""Đổi ngôn ngữ của phần Qt: nút có sẵn của hộp thoại (OK, Cancel, Yes, No) và lịch chọn ngày."""

from PySide6.QtCore import QCoreApplication, QLocale, QTranslator

from .. import i18n
from ..i18n import t

SETTING = "language"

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
