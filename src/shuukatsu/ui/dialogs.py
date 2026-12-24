"""Hộp thoại: sửa tài khoản, thêm sự kiện, chọn cột Excel."""

from PySide6.QtCore import QDate, QTime
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QTimeEdit,
    QVBoxLayout,
)

from ..excel_import import FIELDS, guess_mapping
from ..i18n import t
from ..labels import TOPICS, TRACKS
from ..store import EVENT_KINDS, Account, Event, Store


class FormDialog(QDialog):
    def __init__(self, parent, title: str, intro: str = ""):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(460)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(20)
        if intro:
            layout.addWidget(QLabel(intro, wordWrap=True))
        self.form = QFormLayout()
        self.form.setHorizontalSpacing(16)
        self.form.setVerticalSpacing(12)
        layout.addLayout(self.form)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setObjectName("primary")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _reject_input(self, text: str) -> None:
        QMessageBox.warning(self, self.windowTitle(), text)


class AccountDialog(FormDialog):
    def __init__(self, parent, store: Store, account: Account | None = None):
        super().__init__(parent, t("Sửa tài khoản") if account else t("Thêm tài khoản"))
        self._store, self._account = store, account
        self.name = QLineEdit(account.name if account else "")
        self.url = QLineEdit(account.url if account else "", placeholderText="https://...")
        self.login_id = QLineEdit(account.login_id if account else "")
        self.password = QLineEdit(echoMode=QLineEdit.EchoMode.Password)
        if account:
            self.password.setPlaceholderText(t("để trống = giữ mật khẩu đang lưu"))
        self.note = QLineEdit(account.note if account else "")
        self.form.addRow(t("Tên công ty"), self.name)
        self.form.addRow("URL mypage", self.url)
        self.form.addRow("Login ID", self.login_id)
        self.form.addRow(t("Mật khẩu"), self.password)
        self.form.addRow(t("Ghi chú"), self.note)

    def accept(self) -> None:
        name, url = self.name.text().strip(), self.url.text().strip()
        other = self._store.find(name)
        if not name:
            self._reject_input(t("Cần có tên công ty."))
        elif other and (self._account is None or other.id != self._account.id):
            self._reject_input(t("Đã có công ty trùng tên."))
        elif url and not url.startswith("https://"):
            self._reject_input(t("URL phải bắt đầu bằng https://"))
        else:
            super().accept()

    def fields(self) -> dict[str, str]:
        return {
            "name": self.name.text().strip(),
            "url": self.url.text().strip(),
            "login_id": self.login_id.text().strip(),
            "note": self.note.text().strip(),
        }


class RegisteredDialog(AccountDialog):
    """Đăng ký xong: công ty này thành một tài khoản bình thường."""

    def __init__(self, parent, store: Store, account: Account, url: str):
        super().__init__(parent, store, account)
        self.setWindowTitle(t("Đăng ký xong"))
        intro = QLabel(
            t(
                "Nhập ID và mật khẩu của tài khoản vừa tạo. URL mypage là trang có ô ID và mật "
                "khẩu, không phải link đăng ký. Chưa có ID (vd đang chờ email) thì bấm Cancel, "
                "công ty vẫn nằm ở mục Đang đăng ký."
            ),
            wordWrap=True,
        )
        self.layout().insertWidget(0, intro)
        self.password.setPlaceholderText("")
        self.url.setText(url)

    def accept(self) -> None:
        if not (self.url.text().strip() and self.login_id.text().strip() and self.password.text()):
            self._reject_input(t("Cần có URL mypage, login ID và mật khẩu."))
        else:
            super().accept()


class EventDialog(FormDialog):
    def __init__(self, parent, accounts: list[Account], account_id: int | None = None):
        super().__init__(parent, t("Thêm sự kiện"))
        self.company = QComboBox()
        for account in accounts:
            self.company.addItem(account.name, account.id)
        self.company.setCurrentIndex(max(0, self.company.findData(account_id)))
        self.kind = QComboBox()
        for key, label in EVENT_KINDS.items():
            self.kind.addItem(t(label), key)
        self.topic = QComboBox()
        for key, label in TOPICS.items():
            self.topic.addItem(t(label), key)
        self.track = QComboBox()
        for key, label in (("", "Cả hai"), *TRACKS.items()):
            self.track.addItem(t(label), key)
        self.title = QLineEdit(placeholderText=t("vd Nộp ES, 一次面接"))
        self.day = QDateEdit(QDate.currentDate(), calendarPopup=True, displayFormat=t("dd/MM/yyyy"))
        self.has_time = QCheckBox(t("Có giờ cụ thể"))
        self.time = QTimeEdit(QTime(12, 0), displayFormat="HH:mm", enabled=False)
        self.time.setButtonSymbols(QTimeEdit.ButtonSymbols.NoButtons)
        self.has_time.toggled.connect(self.time.setEnabled)
        self.form.addRow(t("Công ty"), self.company)
        self.form.addRow(t("Loại"), self.kind)
        self.form.addRow(t("Nhóm"), self.topic)
        self.form.addRow(t("Khối"), self.track)
        self.form.addRow(t("Việc"), self.title)
        self.form.addRow(t("Ngày"), self.day)
        self.form.addRow(self.has_time, self.time)

    def accept(self) -> None:
        if self.title.text().strip():
            super().accept()
        else:
            self._reject_input(t("Cần ghi việc gì."))

    def account_id(self) -> int:
        return self.company.currentData()

    def event_data(self) -> Event:
        return Event(
            self.kind.currentData(),
            self.day.date().toString("yyyy-MM-dd"),
            self.time.time().toString("HH:mm") if self.has_time.isChecked() else "",
            self.title.text().strip(),
            track=self.track.currentData(),
            topic=self.topic.currentData(),
            sorted_by_user=True,
        )


class MappingDialog(FormDialog):
    """Người dùng xác nhận cột nào là cột nào. Chỉ hiện tên cột, không hiện giá trị."""

    def __init__(self, parent, headers: list[str]):
        intro = t("Kiểm tra cột nào trong file ứng với mục nào:")
        super().__init__(parent, t("Import từ Excel"), intro)
        guess = guess_mapping(headers)
        self._boxes: dict[str, QComboBox] = {}
        for name, label in FIELDS.items():
            box = QComboBox()
            box.addItem(t("(không có)"), None)
            for i, header in enumerate(headers):
                box.addItem(header or t("(cột {number}, không tên)", number=i + 1), i)
            box.setCurrentIndex(guess[name] + 1 if name in guess else 0)
            self._boxes[name] = box
            self.form.addRow(t(label), box)

    def accept(self) -> None:
        columns = list(self.mapping().values())
        if "name" not in self.mapping():
            self._reject_input(t("Cần chọn cột tên công ty."))
        elif len(columns) != len(set(columns)):
            self._reject_input(t("Hai mục đang chọn cùng một cột."))
        else:
            super().accept()

    def mapping(self) -> dict[str, int]:
        return {
            name: box.currentData()
            for name, box in self._boxes.items()
            if box.currentData() is not None
        }
