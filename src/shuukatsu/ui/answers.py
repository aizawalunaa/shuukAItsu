"""Kho câu trả lời ES: lưu 志望動機, ガクチカ... theo công ty để xem lại và sao chép."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..es import count_chars
from ..store import Account, Answer, Store
from . import motion, theme
from .dialogs import FormDialog

TOPICS = ("志望動機", "ガクチカ", "自己PR", "研究内容", "長所・短所", "入社後にやりたいこと")
COMMON = "Dùng chung"
PREVIEW = 160


class AnswerDialog(FormDialog):
    def __init__(self, parent, accounts: list[Account], answer: Answer | None = None):
        super().__init__(parent, "Sửa câu trả lời" if answer else "Thêm câu trả lời")
        self.setMinimumWidth(560)
        self.company = QComboBox()
        self.company.addItem(COMMON, None)
        for account in accounts:
            self.company.addItem(account.name, account.id)
        self.topic = QComboBox(editable=True)
        self.topic.addItems(TOPICS)
        self.limit = QSpinBox(maximum=5000, singleStep=50, specialValueText="Không giới hạn")
        self.limit.setSuffix(" chữ")
        self.limit.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.text = QPlainTextEdit()
        self.text.setMinimumHeight(260)
        self.counter = QLabel(objectName="muted")
        if answer:
            self.company.setCurrentIndex(max(0, self.company.findData(answer.account_id)))
            self.topic.setCurrentText(answer.topic)
            self.limit.setValue(answer.char_limit)
            self.text.setPlainText(answer.text)
        self.text.textChanged.connect(self._count)
        self.limit.valueChanged.connect(self._count)
        self.form.addRow("Công ty", self.company)
        self.form.addRow("Câu hỏi", self.topic)
        self.form.addRow("Giới hạn", self.limit)
        self.form.addRow("Trả lời", self.text)
        self.form.addRow("", self.counter)
        self._count()

    def _count(self) -> None:
        used, limit = count_chars(self.text.toPlainText()), self.limit.value()
        self.counter.setText(f"{used}/{limit} chữ" if limit else f"{used} chữ")
        over = limit and used > limit
        theme.set_tone(self.counter, "danger" if over else "")

    def accept(self) -> None:
        if self.topic.currentText().strip() and self.text.toPlainText().strip():
            super().accept()
        else:
            self._reject_input("Cần có câu hỏi và câu trả lời.")

    def fields(self) -> dict:
        return {
            "account_id": self.company.currentData(),
            "topic": self.topic.currentText().strip(),
            "text": self.text.toPlainText().strip(),
            "char_limit": self.limit.value(),
        }


class _Card(QFrame):
    edit = Signal(int)
    delete = Signal(int)

    def __init__(self, answer: Answer, company: str):
        super().__init__(objectName="answerCard")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self._answer = answer
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 10, 10, 14)
        layout.setSpacing(4)
        used = count_chars(answer.text)
        size = f"{used}/{answer.char_limit}" if answer.char_limit else str(used)
        top = QHBoxLayout()
        top.setSpacing(4)
        top.addWidget(theme.ElidedLabel(answer.topic, "topic"), 1)
        count = QLabel(size, objectName="figure", toolTip="Số chữ")
        if answer.char_limit and used > answer.char_limit:
            theme.set_tone(count, "danger")
        top.addWidget(count)
        top.addSpacing(6)
        self.copy = theme.tool_button("copy", "Sao chép", self._copy, "muted")
        top.addWidget(self.copy)
        for icon, tip, signal in (("edit", "Sửa", self.edit), ("delete", "Xóa", self.delete)):
            top.addWidget(theme.tool_button(icon, tip, lambda s=signal: s.emit(answer.id), "muted"))
        layout.addLayout(top)
        edited = f"{company}, sửa {answer.updated_at[:10]}"
        layout.addWidget(theme.ElidedLabel(edited, "muted"))
        flat = " ".join(answer.text.split())
        preview = QLabel(flat[:PREVIEW] + ("…" if len(flat) > PREVIEW else ""), wordWrap=True)
        preview.setTextFormat(Qt.TextFormat.PlainText)
        layout.addSpacing(4)
        layout.addWidget(preview)

    def _copy(self) -> None:
        QGuiApplication.clipboard().setText(self._answer.text)
        theme.set_icon(self.copy, "check", "good")
        self.copy.setToolTip("Đã sao chép")


class AnswersPage(QScrollArea):
    def __init__(self, store: Store):
        super().__init__(objectName="answers", widgetResizable=True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._store = store
        body = QWidget(objectName="dashboardBody")
        outer = QVBoxLayout(body)
        outer.setContentsMargins(24, 22, 24, 24)
        outer.setSpacing(8)
        top = QHBoxLayout()
        top.addWidget(QLabel("Kho ES", objectName="headline"))
        top.addStretch()
        add = QPushButton("Thêm", objectName="primary")
        add.clicked.connect(lambda _=False: self._edit(None))
        top.addWidget(add)
        outer.addLayout(top)
        self.search = QLineEdit(
            placeholderText="Tìm theo công ty, câu hỏi, nội dung", clearButtonEnabled=True
        )
        self.search.textChanged.connect(lambda _text: self.refresh())
        outer.addWidget(self.search)
        outer.addSpacing(8)
        self._list = QVBoxLayout()
        self._list.setSpacing(16)
        outer.addLayout(self._list)
        outer.addStretch()
        self.setWidget(body)
        motion.SmoothScroll(self)

    def refresh(self) -> None:
        theme.clear_layout(self._list)
        names = {a.id: a.name for a in self._store.accounts()}
        needle = self.search.text().strip().casefold()
        for answer in self._store.answers():
            company = names.get(answer.account_id, COMMON)
            if needle not in f"{company}\n{answer.topic}\n{answer.text}".casefold():
                continue
            card = _Card(answer, company)
            # Thẻ sắp bị vẽ lại, nên chờ xử lý xong cú bấm đã
            card.edit.connect(self._edit, Qt.ConnectionType.QueuedConnection)
            card.delete.connect(self._delete, Qt.ConnectionType.QueuedConnection)
            self._list.addWidget(card)
        if not self._list.count():
            text = (
                "Không tìm thấy câu trả lời nào."
                if needle
                else "Lưu 志望動機, ガクチカ, 自己PR đã viết vào đây để dùng lại cho công ty sau."
            )
            self._list.addWidget(QLabel(text, objectName="muted", wordWrap=True))

    def _edit(self, answer_id: int | None) -> None:
        answer = self._store.answer(answer_id) if answer_id else None
        dialog = AnswerDialog(self, self._store.accounts(), answer)
        if dialog.exec():
            self._store.save_answer(answer_id, **dialog.fields())
            self.refresh()

    def _delete(self, answer_id: int) -> None:
        topic = self._store.answer(answer_id).topic
        question = f"Xóa câu trả lời “{topic}”?"
        answer = QMessageBox.question(self, "Xóa câu trả lời", question)
        if answer == QMessageBox.StandardButton.Yes:
            self._store.delete_answer(answer_id)
            self.refresh()
