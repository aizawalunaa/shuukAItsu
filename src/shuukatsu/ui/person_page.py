"""Trang Hồ sơ: thông tin để điền form đăng ký. Đổi gì là lưu ngay, không có nút OK."""

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFormLayout,
    QFrame,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import person
from ..store import Store
from . import motion, theme

SAVE_MS = 400
INTRO = (
    "Nhập một lần. Mở form đăng ký của công ty nào thì app tự điền các ô khớp với hồ sơ, "
    "bạn xem lại rồi tự bấm nút. Hồ sơ nằm trên máy này, không gửi cho AI. Đừng ghi mật khẩu ở đây."
)


class _TextBox(QPlainTextEdit):
    """Ô nhiều dòng, dùng như QLineEdit."""

    textEdited = Signal(str)

    def __init__(self, example: str):
        super().__init__(placeholderText=example, tabChangesFocus=True)
        self.setFixedHeight(120)
        self.textChanged.connect(lambda: self.textEdited.emit(self.text()))

    def text(self) -> str:
        return self.toPlainText()

    def setText(self, text: str) -> None:
        self.blockSignals(True)  # app đặt chữ vào, không phải người dùng gõ
        self.setPlainText(text)
        self.blockSignals(False)


class PersonPage(QScrollArea):
    def __init__(self, store: Store):
        super().__init__(objectName="settings", widgetResizable=True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._store = store
        self._timer = QTimer(self, singleShot=True, interval=SAVE_MS)
        self._timer.timeout.connect(self._save)
        self.fields: dict[str, QLineEdit | _TextBox] = {}
        self._warnings: dict[str, QLabel] = {}

        body = QWidget(objectName="dashboardBody")
        outer = QVBoxLayout(body)
        outer.setContentsMargins(24, 22, 24, 24)
        outer.setSpacing(8)
        outer.addWidget(QLabel("Hồ sơ", objectName="headline"))
        outer.addWidget(QLabel(INTRO, objectName="muted", wordWrap=True))
        self.home_same = QCheckBox("Giống 現住所")
        for title, fields in person.SECTIONS:
            self._add_section(outer, title, fields)
        self.home_same.toggled.connect(self._on_home_same)
        outer.addStretch()
        self.setWidget(body)
        motion.SmoothScroll(self)

    def _add_section(self, outer: QVBoxLayout, title: str, fields) -> None:
        outer.addSpacing(14)
        outer.addWidget(QLabel(title, objectName="section"))
        card = QFrame(objectName="answerCard")
        form = QFormLayout(card)
        form.setContentsMargins(16, 14, 16, 14)
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(10)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignVCenter)
        if fields[0][0].startswith("home_"):
            form.addRow("", self.home_same)
        for key, label, example in fields:
            field = _TextBox(example) if key in person.LONG else QLineEdit(placeholderText=example)
            field.setAccessibleName(f"{title} {label}")
            field.textEdited.connect(lambda _text: self._timer.start())
            warning = QLabel(visible=False, wordWrap=True)
            theme.set_tone(warning, "danger")
            cell = QVBoxLayout()
            cell.setSpacing(2)
            cell.addWidget(field)
            cell.addWidget(warning)
            form.addRow(label, cell)
            self.fields[key], self._warnings[key] = field, warning
        outer.addWidget(card)

    def _on_home_same(self, same: bool) -> None:
        for key, field in self.fields.items():
            if key.startswith("home_"):
                field.setEnabled(not same)
        self._timer.start()

    def _current(self) -> dict[str, str]:
        values = {key: field.text() for key, field in self.fields.items()}
        return {**values, person.HOME_SAME: "1" if self.home_same.isChecked() else ""}

    def _save(self) -> None:
        person.save(self._store, self._current())
        self._show_problems()

    def _show_problems(self) -> None:
        found = person.problems(self._current())
        for key, label in self._warnings.items():
            label.setText(f"App chưa điền được mục này: {found[key]}." if key in found else "")
            label.setVisible(key in found)

    def flush(self) -> None:
        """Lưu ngay phần vừa gõ, khi rời trang hoặc đóng app."""
        if self._timer.isActive():
            self._timer.stop()
            self._save()

    def hideEvent(self, event) -> None:
        self.flush()
        super().hideEvent(event)

    def refresh(self) -> None:
        self.flush()
        saved = person.load(self._store)
        for key, field in self.fields.items():
            field.setText(saved.get(key, ""))
        self.home_same.setChecked(saved.get(person.HOME_SAME) == "1")
        self._timer.stop()  # đặt lại ô chọn không phải là người dùng sửa
        self._show_problems()
