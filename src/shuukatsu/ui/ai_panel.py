"""Ngăn AI bên phải: khung chat về trang đang mở, tóm tắt, xem lại bản tóm tắt cũ."""

import re

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..store import Store
from . import motion, theme
from .ai_chat import SUGGESTIONS, AIChat, Message
from .browser import CompanySession


class _Input(QPlainTextEdit):
    submitted = Signal()

    def __init__(self):
        super().__init__(placeholderText="Hỏi về trang đang mở (Enter để gửi)")
        self.setFixedHeight(66)
        self.setTabChangesFocus(True)
        self.setAccessibleName("Câu hỏi cho AI")

    def keyPressEvent(self, event) -> None:
        enter = event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
        if enter and not event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.submitted.emit()
        else:
            super().keyPressEvent(event)


def _wrapped(text: str, markdown: bool = False, name: str = "") -> QLabel:
    label = QLabel(objectName=name, wordWrap=True)
    label.setTextFormat(Qt.TextFormat.MarkdownText if markdown else Qt.TextFormat.PlainText)
    if markdown:  # tiêu đề Markdown quá to so với khung chat
        text = text.replace("![", "! [")  # Qt tải ảnh ngay, kể cả từ máy khác trong mạng
        text = re.sub(r"^#{1,6}\s*(.+?)\s*$", r"\n**\1**\n", text, flags=re.M)
    label.setText(text)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    policy = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)
    policy.setHeightForWidth(True)
    label.setSizePolicy(policy)
    return label


class AIPanel(QWidget):
    updated = Signal()  # có bản tóm tắt hoặc sự kiện mới
    close_requested = Signal()

    def __init__(self, store: Store):
        super().__init__(objectName="aiPanel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self._store = store
        self.chat = AIChat(store, self)
        self.chat.updated.connect(self.updated)
        self.forget, self.forget_all = self.chat.forget, self.chat.forget_all
        self.busy, self.show_news = self.chat.busy, self.chat.show_news
        self.show_last_summary, self.transcript = self.chat.show_last_summary, self.chat.transcript
        self._say = self.chat._say

        header = QWidget(objectName="aiHeader")
        header.setFixedHeight(46)
        top = QHBoxLayout(header)
        top.setContentsMargins(14, 0, 8, 0)
        self.heading = theme.ElidedLabel("Hỏi AI", "barTitle")
        top.addWidget(self.heading, 1)
        self.history_button = theme.tool_button(
            "history", "Các bản tóm tắt đã lưu", self._show_history
        )
        top.addWidget(self.history_button)
        top.addWidget(theme.tool_button("close", "Ẩn ngăn AI", self.close_requested.emit))

        self._messages = QVBoxLayout()
        self._messages.setContentsMargins(12, 12, 12, 12)
        self._messages.setSpacing(10)
        body = QWidget()
        body.setLayout(self._messages)
        self._scroll = QScrollArea(widgetResizable=True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setWidget(body)
        motion.SmoothScroll(self._scroll)
        self._anchor: QWidget | None = None  # chỗ cần đưa lên đầu khung sau khi vẽ

        self.summarize_button = QPushButton("Tóm tắt trang này", objectName="primary")
        self.summarize_button.clicked.connect(lambda _=False: self.summarize())
        self._chips = [QPushButton(text, objectName="chip") for text in SUGGESTIONS]
        self.include_visited = QCheckBox("Kèm các trang đã mở trong phiên này")
        self.question = _Input()
        self.question.submitted.connect(self._ask)
        self.send_button = theme.tool_button("send", "Gửi", self._ask, "accent")
        self.stop_button = theme.tool_button("stop", "Dừng", self.chat.stop, "danger")

        bottom = QVBoxLayout()
        bottom.setContentsMargins(12, 8, 12, 12)
        bottom.setSpacing(8)
        chips = QHBoxLayout()
        chips.setSpacing(6)
        for chip, text in zip(self._chips, SUGGESTIONS.values(), strict=True):
            chip.clicked.connect(lambda _=False, text=text: self._start(text))
            chips.addWidget(chip)
        chips.addStretch()
        bottom.addWidget(self.summarize_button)
        bottom.addLayout(chips)
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(self.question, 1)
        row.addWidget(self.send_button, 0, Qt.AlignmentFlag.AlignBottom)
        row.addWidget(self.stop_button, 0, Qt.AlignmentFlag.AlignBottom)
        bottom.addLayout(row)
        bottom.addWidget(self.include_visited)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 0, 0, 0)  # chừa vạch chia khung
        layout.setSpacing(0)
        layout.addWidget(header)
        layout.addWidget(self._scroll, 1)
        layout.addLayout(bottom)
        self.chat.changed.connect(self._render)
        self.set_session(None)

    # --- hiển thị ---
    def set_session(self, session: CompanySession | None) -> None:
        self.chat.set_session(session)

    def _render(self) -> None:
        session = self.chat.session
        name = self._store.account(session.account_id).name if session else ""
        self.heading.setText(f"Hỏi AI về {name}" if name else "Hỏi AI")
        while item := self._messages.takeAt(0):
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        self._anchor = None
        for message in self.chat.messages():
            bubble = self._bubble(message)
            self._messages.addWidget(bubble)
            bubble.show()  # hiện ngay để tính được vị trí
            if message.role in ("ai", "news"):
                self._anchor = bubble
            elif message.role == "user":
                self._anchor = None  # câu trả lời chưa tới
        if hint := self.chat.hint():
            self._add_hint(hint)
        self._messages.addStretch()
        self._update_enabled()
        QTimer.singleShot(0, self, self._reveal)

    def _reveal(self) -> None:
        """Câu trả lời mới thì đọc từ đầu, đang chờ trả lời thì ở cuối khung chat."""
        QApplication.sendPostedEvents(self._scroll.widget(), QEvent.Type.LayoutRequest)
        bar = self._scroll.verticalScrollBar()
        if self._anchor is None or self.chat.busy():
            bar.setValue(bar.maximum())
        else:
            bar.setValue(self._anchor.y() - self._messages.spacing())

    def _add_hint(self, text: str) -> None:
        self._messages.addWidget(_wrapped(text, name="muted"))

    def _bubble(self, message: Message) -> QWidget:
        if message.role == "note":
            return _wrapped(message.text, name="muted")
        user = message.role == "user"
        holder = QWidget()
        outer = QVBoxLayout(holder)
        outer.setContentsMargins(36 if user else 0, 0, 0, 0)
        frame = QFrame(objectName="userBubble" if user else "aiBubble")
        inner = QVBoxLayout(frame)
        inner.setContentsMargins(12, 9, 12, 10)
        inner.setSpacing(4)
        if message.caption:
            inner.addWidget(theme.ElidedLabel(message.caption, "muted"))
        inner.addWidget(_wrapped(message.text, markdown=message.role == "ai"))
        outer.addWidget(frame)
        return holder

    def _update_enabled(self) -> None:
        busy = self.chat.busy()
        ready = self.chat.session is not None and not busy
        for widget in (self.summarize_button, self.question, self.send_button, *self._chips):
            widget.setEnabled(ready)
        self.history_button.setEnabled(self.chat.session is not None)
        self.send_button.setVisible(not busy)
        self.stop_button.setVisible(busy)

    def _show_history(self) -> None:
        if not self.chat.session:
            return
        account_id = self.chat.session.account_id
        menu = QMenu(self)
        for item in self.chat.history():
            action = menu.addAction(f"{item.created_at}  {item.page_title[:40]}")
            action.triggered.connect(
                lambda _=False, item=item: self.chat.show_summary(account_id, item)
            )
        if menu.isEmpty():
            menu.addAction("Chưa có bản tóm tắt nào").setEnabled(False)
        menu.exec(self.history_button.mapToGlobal(self.history_button.rect().bottomLeft()))

    # --- hỏi AI ---
    def summarize(self) -> None:
        self._start(None)

    def _ask(self) -> None:
        question = self.question.toPlainText().strip()
        if question and self.send_button.isEnabled():
            self.question.clear()
            self._start(question)

    def _start(self, question: str | None) -> None:
        self.chat.start(question, self.include_visited.isChecked())

    def shutdown(self) -> None:
        self.chat.shutdown()
