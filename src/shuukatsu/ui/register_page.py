"""Đăng ký tài khoản mới ngay trong app: trang bắt đầu, và thanh thao tác khi đang đăng ký."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import person, scan
from ..store import Account, Store
from . import motion, theme

INTRO = (
    "Dán link đăng ký, app mở form và điền theo Hồ sơ. Bạn xem lại, điền ô viền cam, "
    "tự bấm 次へ và 登録. App tự lưu mẫu form của từng bước để chỉnh cho lần sau điền đúng hơn. "
    "Mẫu chỉ nằm trên máy và không có nội dung bạn điền."
)


def samples_text(count: int) -> str:
    return f"Đã lưu {count} mẫu form" if count else "Chưa lưu mẫu form nào"


class RegisterPage(QScrollArea):
    start = Signal(str, str)  # tên công ty, link
    resume = Signal(int)
    finish = Signal(int)
    drop = Signal(int)
    open_person = Signal()

    def __init__(self, store: Store):
        super().__init__(objectName="settings", widgetResizable=True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._store = store
        body = QWidget(objectName="dashboardBody")
        outer = QVBoxLayout(body)
        outer.setContentsMargins(24, 22, 24, 24)
        outer.setSpacing(8)
        outer.addWidget(QLabel("Đăng ký mới", objectName="headline"))
        outer.addWidget(QLabel(INTRO, objectName="muted", wordWrap=True))
        outer.addSpacing(14)

        card = QFrame(objectName="answerCard")
        form = QFormLayout(card)
        form.setContentsMargins(16, 14, 16, 14)
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(10)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.name = QLineEdit(placeholderText="株式会社...")
        self.url = QLineEdit(placeholderText="https://... trang đăng ký, hoặc trang có 新規登録")
        self.problem = QLabel(visible=False, wordWrap=True)
        self.problem.setTextFormat(Qt.TextFormat.PlainText)
        theme.set_tone(self.problem, "danger")
        go = QPushButton("Mở form đăng ký", objectName="primary")
        go.clicked.connect(lambda _=False: self._start())
        self.name.returnPressed.connect(self.url.setFocus)
        self.url.returnPressed.connect(self._start)
        cell = QVBoxLayout()
        cell.setSpacing(10)
        cell.addWidget(self.url)
        cell.addWidget(self.problem)
        cell.addWidget(go, 0, Qt.AlignmentFlag.AlignLeft)
        form.addRow("Tên công ty", self.name)
        form.addRow("Link", cell)
        outer.addWidget(card)

        self.no_person = QPushButton("Hồ sơ còn trống. Bấm để nhập trước", objectName="chip")
        self.no_person.clicked.connect(lambda _=False: self.open_person.emit())
        outer.addWidget(self.no_person, 0, Qt.AlignmentFlag.AlignLeft)
        outer.addSpacing(14)
        self._title = QLabel("Đang đăng ký", objectName="section")
        outer.addWidget(self._title)
        self._list = QVBoxLayout()
        self._list.setSpacing(8)
        outer.addLayout(self._list)
        outer.addStretch()
        self.setWidget(body)
        motion.SmoothScroll(self)

    def _start(self) -> None:
        name, url = self.name.text().strip(), self.url.text().strip()
        known = self._store.find(name)
        if not name:
            self.say("Cần có tên công ty.")
        elif known and not known.registering:
            self.say(f"{name} đã có trong app. Đặt tên khác nếu bạn vẫn muốn đăng ký thêm.")
        elif not url.startswith("https://"):
            self.say("Link phải bắt đầu bằng https://")
        else:
            self.name.clear()
            self.url.clear()
            self.say("")
            self.start.emit(name, url)

    def say(self, text: str) -> None:
        self.problem.setText(text)
        self.problem.setVisible(bool(text))

    def refresh(self) -> None:
        self.no_person.setVisible(not person.load(self._store))
        theme.clear_layout(self._list)
        waiting = [a for a in self._store.accounts() if a.registering]
        self._title.setVisible(bool(waiting))
        for account in waiting:
            self._list.addWidget(self._row(account))

    def _row(self, account: Account) -> QFrame:
        card = QFrame(objectName="answerCard")
        row = QHBoxLayout(card)
        row.setContentsMargins(16, 10, 10, 10)
        row.setSpacing(8)
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addWidget(theme.ElidedLabel(account.name, "topic"))
        words.addWidget(theme.ElidedLabel(samples_text(scan.count_forms(account.id)), "muted"))
        row.addLayout(words, 1)
        for text, signal in (("Mở tiếp", self.resume), ("Đăng ký xong", self.finish)):
            button = QPushButton(text, objectName="chip")
            button.clicked.connect(lambda _=False, s=signal: s.emit(account.id))
            row.addWidget(button)
        drop = theme.tool_button(
            "delete", "Bỏ, xóa khỏi app", lambda: self.drop.emit(account.id), "muted"
        )
        row.addWidget(drop)
        return card


class RegisterBar(QFrame):
    """Hiện trên trang web khi công ty đang mở là công ty đang đăng ký dở."""

    fill = Signal()
    open_link = Signal()
    save = Signal()
    finish = Signal()

    def __init__(self):
        super().__init__(objectName="findBar", visible=False)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 6, 8, 6)
        row.setSpacing(6)
        self.label = theme.ElidedLabel(name="muted")
        row.addWidget(self.label, 1)
        save_tip = "App tự lưu khi trang có form. Bấm nếu số mẫu không tăng"
        for text, tip, signal, name in (
            ("Điền lại", "Điền hồ sơ vào các ô còn trống", self.fill, "chip"),
            ("Link email", "Mở link đăng ký site gửi qua email", self.open_link, "chip"),
            ("Lưu mẫu", save_tip, self.save, "chip"),
            ("Đăng ký xong", "Nhập ID và mật khẩu vừa tạo", self.finish, "primary"),
        ):
            button = QPushButton(text, objectName=name, toolTip=tip)
            button.clicked.connect(lambda _=False, s=signal: s.emit())
            row.addWidget(button)

    def show_count(self, count: int) -> None:
        self.label.setText(samples_text(count))
