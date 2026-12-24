"""Các mảnh nhỏ của khung giữa: dòng thông báo, trang trống, trang chờ, ô tìm trong trang."""

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWebEngineCore import QWebEngineFindTextResult, QWebEnginePage
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..i18n import t
from . import theme

TOAST_MS = 6000


class Banner(QFrame):
    """Dòng thông báo màu vàng, có thể kèm một nút. Rỗng thì ẩn."""

    def __init__(self, action: str = "", slot=None):
        super().__init__(objectName="banner", visible=False)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 7, 8, 7)
        self._sign = QLabel()
        self.label = QLabel(wordWrap=True)
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        row.addWidget(self._sign, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(self.label, 1)
        if action:
            button = QPushButton(action)
            button.clicked.connect(lambda _=False: slot())
            row.addWidget(button)
        row.addWidget(theme.tool_button("close", "Đóng thông báo", self.hide, "on_banner"))
        self._paint()
        theme.notifier.changed.connect(self._paint)

    def _paint(self) -> None:
        self._sign.setPixmap(theme.icon("warning", "on_banner").pixmap(16, 16))

    def say(self, text: str) -> None:
        self.label.setText(text)
        self.setVisible(bool(text))


class EmptyPage(QWidget):
    """Hiện thay cho trang web khi không mở được công ty."""

    add_url = Signal()

    def __init__(self):
        super().__init__(objectName="emptyPage")
        layout = QVBoxLayout(self)
        self.label = QLabel(alignment=Qt.AlignmentFlag.AlignCenter, wordWrap=True)
        self._button = QPushButton("Thêm URL", objectName="primary")
        self._button.clicked.connect(lambda _=False: self.add_url.emit())
        layout.addStretch()
        layout.addWidget(self.label)
        layout.addSpacing(8)
        layout.addWidget(self._button, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addStretch()

    def say(self, text: str, need_url: bool) -> None:
        self.label.setText(text)
        self._button.setVisible(need_url)


class OpeningPage(QWidget):
    """Hiện trong lúc trang mới mở còn trắng hoặc app đang đăng nhập, để màn hình không nháy."""

    skip = Signal()

    def __init__(self):
        super().__init__(objectName="emptyPage")
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        center = Qt.AlignmentFlag.AlignCenter
        self._picture = QLabel(alignment=center)
        self._name = QLabel(objectName="section", alignment=center)
        self._name.setTextFormat(Qt.TextFormat.PlainText)
        self.status = QLabel(objectName="muted", alignment=center)
        bar = QProgressBar(textVisible=False, minimum=0, maximum=0)
        bar.setFixedSize(160, 2)
        button = QPushButton("Xem trang ngay", objectName="chip")
        button.clicked.connect(lambda _=False: self.skip.emit())
        layout.addStretch()
        for widget in (self._picture, self._name, self.status, bar):
            layout.addWidget(widget, 0, center)
        layout.addSpacing(6)
        layout.addWidget(button, 0, center)
        layout.addStretch()

    def show_account(self, name: str, account_id: int) -> None:
        self._picture.setPixmap(theme.avatar(name, account_id, 48))
        self._name.setText(name)

    def say(self, text: str) -> None:
        self.status.setText(text or "Đang mở trang...")


class Toast(QFrame):
    """Thông báo ngắn nổi ở cạnh dưới, tự tắt. Có thể kèm một nút, thường là Hoàn tác."""

    def __init__(self, parent: QWidget):
        super().__init__(parent, objectName="toast", visible=False)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 8, 8, 8)
        row.setSpacing(12)
        self.label = QLabel()
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.button = QPushButton(objectName="chip")
        self.button.clicked.connect(lambda _=False: self._act())
        row.addWidget(self.label)
        row.addWidget(self.button)
        row.addWidget(theme.tool_button("close", "Đóng", self.hide))
        self._slot = None
        self._timer = QTimer(self, singleShot=True, interval=TOAST_MS)
        self._timer.timeout.connect(self.hide)
        parent.installEventFilter(self)

    def say(self, text: str, action: str = "", slot=None) -> None:
        self.label.setText(text)
        self.button.setText(action)
        self.button.setVisible(bool(action))
        self._slot = slot
        self._place()
        self.show()
        self.raise_()
        self._timer.start()

    def _act(self) -> None:
        self.hide()
        if self._slot:
            self._slot()

    def _place(self) -> None:
        room = self.parentWidget().size()
        self.setMaximumWidth(room.width() - 32)
        self.adjustSize()
        self.move((room.width() - self.width()) // 2, room.height() - self.height() - 20)

    def eventFilter(self, _parent, event) -> bool:
        if event.type() == QEvent.Type.Resize and not self.isHidden():
            self._place()
        return False

    def enterEvent(self, event) -> None:
        self._timer.stop()  # đang định bấm thì đừng biến mất
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._timer.start()
        super().leaveEvent(event)


class FindBar(QFrame):
    """Tìm chữ trong trang web đang mở (Ctrl+F)."""

    def __init__(self):
        super().__init__(objectName="findBar", visible=False)
        self._view = None
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 5, 8, 5)
        row.setSpacing(4)
        self.input = QLineEdit(placeholderText=t("Tìm trong trang"))
        self.input.setMaximumWidth(320)
        self.input.textChanged.connect(lambda _text: self._find())
        self.input.installEventFilter(self)
        self.count = QLabel(objectName="muted")
        row.addWidget(self.input, 1)
        row.addWidget(self.count)
        row.addWidget(
            theme.tool_button("up", t("Chỗ trước (Shift+Enter)"), lambda: self._find(True))
        )
        row.addWidget(theme.tool_button("down", t("Chỗ sau (Enter)"), self._find))
        row.addStretch()
        row.addWidget(theme.tool_button("close", t("Đóng (Esc)"), self.close_bar))

    def open_for(self, view) -> None:
        self._view = view
        self.show()
        self.input.setFocus()
        self.input.selectAll()
        self._find()

    def close_bar(self) -> None:
        if self._view is not None:
            self._view.findText("")  # bỏ tô màu
            self._view.setFocus()
        self._view = None
        self.hide()

    def _find(self, back: bool = False) -> None:
        if self._view is None:
            return
        text = self.input.text()
        flags = QWebEnginePage.FindFlag.FindBackward if back else QWebEnginePage.FindFlag(0)
        self._view.findText(text, flags, self._on_found)
        if not text:
            self.count.setText("")

    def _on_found(self, result: QWebEngineFindTextResult) -> None:
        if self.input.text():
            total = result.numberOfMatches()
            self.count.setText(f"{result.activeMatch()}/{total}" if total else t("Không thấy"))

    def eventFilter(self, _input, event) -> bool:
        if event.type() != QEvent.Type.KeyPress:
            return False
        if event.key() == Qt.Key.Key_Escape:
            self.close_bar()
            return True
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._find(bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
            return True
        return False
