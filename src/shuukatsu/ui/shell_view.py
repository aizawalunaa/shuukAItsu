"""Khung web hiện vỏ app: trang tĩnh trong thư mục shell/, không mạng, không ghi gì ra đĩa."""

from pathlib import Path

from PySide6.QtCore import QEvent, QFile, QIODevice, Qt, QUrl, QUrlQuery
from PySide6.QtGui import QColor
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import (
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineScript,
    QWebEngineSettings,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QWidget

from .. import diagnostics
from ..diagnostics import Code, Kind
from . import theme
from .bridge import Bridge
from .motion import animations_on

INDEX = Path(__file__).parent / "shell" / "index.html"


def look() -> dict[str, str]:
    """Vỏ không tự biết app đang chọn sáng hay tối, nên Python nói cho nó."""
    return {
        "mode": "dark" if theme.is_dark() else "light",
        "motion": "on" if animations_on() else "off",
    }


class _Page(QWebEnginePage):
    """Chỉ ở yên tại index.html, không link nào đưa vỏ đi chỗ khác được."""

    def __init__(self, profile: QWebEngineProfile, parent: QWidget):
        super().__init__(profile, parent)
        self.complaints: list[str] = []  # lỗi JavaScript, để test thấy

    def acceptNavigationRequest(self, url: QUrl, _kind, _is_main_frame) -> bool:
        return url.isLocalFile() and Path(url.toLocalFile()) == INDEX

    def createWindow(self, _type):
        return None

    def javaScriptConsoleMessage(self, level, message, line, source) -> None:
        # Không in ra console: chữ trong lỗi có thể kèm dữ liệu cá nhân
        if level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
            script = (Path(source).name, line)
            diagnostics.record(Kind.ERROR, Code.SHELL_SCRIPT, script=script)
            self.complaints.append(f"{Path(source).name}:{line} {message}")


class ShellView(QWebEngineView):
    def __init__(self, bridge: Bridge, parent: QWidget):
        super().__init__(parent)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self._profile = QWebEngineProfile(parent)  # không tên thì không ghi gì ra đĩa
        # Con lăn trượt tới chỗ mới thay vì nhảy từng nấc. Windows tắt ảnh động thì tự tắt theo
        smooth = QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled
        self._profile.settings().setAttribute(smooth, True)
        page = _Page(self._profile, self)
        page.setBackgroundColor(QColor(theme.color("base")))  # không thì nháy trắng lúc mở
        self.setPage(page)

        library = QFile(":/qtwebchannel/qwebchannel.js")
        library.open(QIODevice.OpenModeFlag.ReadOnly)
        script = QWebEngineScript()
        script.setSourceCode(bytes(library.readAll()).decode("utf-8"))
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        page.scripts().insert(script)
        self._channel = QWebChannel(self)
        self._channel.registerObject("bridge", bridge)
        page.setWebChannel(self._channel)

        url, query = QUrl.fromLocalFile(str(INDEX)), QUrlQuery()
        for name, value in look().items():
            query.addQueryItem(name, value)
        url.setQuery(query)
        self.load(url)

    def childEvent(self, event) -> None:
        if event.added() and event.child().isWidgetType():  # khung vẽ, Qt tạo sau khi tải trang
            event.child().installEventFilter(self)
        super().childEvent(event)

    def eventFilter(self, _watched, event) -> bool:
        """Ctrl + lăn chuột không được phóng to vỏ.

        Chặn ở đây chứ không ở JavaScript: trang có bộ nghe con lăn chặn được sự kiện thì mọi cú
        cuộn phải chờ JavaScript chạy xong, nên cuộn bị giựt.
        """
        zooming = Qt.KeyboardModifier.ControlModifier
        return event.type() == QEvent.Type.Wheel and bool(event.modifiers() & zooming)

    def paint_back(self) -> None:
        self.page().setBackgroundColor(QColor(theme.color("base")))

    def shut(self) -> None:
        """Trang phải bị xóa trước profile của nó."""
        self.page().deleteLater()
        self._profile.deleteLater()
