"""Các nút điều khiển trang web của công ty đang mở."""

from PySide6.QtCore import QPoint, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QMessageBox,
    QToolButton,
    QWidget,
)

from ..i18n import t
from . import theme
from .browser import CompanySession


def ask_link(parent: QWidget, session: CompanySession) -> None:
    title = t("Mở link đăng ký")
    text, ok = QInputDialog.getText(parent, title, t("Dán link (https://...):"))
    if not ok or not (url := text.strip()):
        return
    if url.startswith("https://"):
        session.open_link(url)
    else:
        QMessageBox.warning(parent, title, t("Link phải bắt đầu bằng https://"))


class WebBar(QWidget):
    menu_requested = Signal(QPoint)
    retry_login = Signal()

    def __init__(self):
        super().__init__()
        self._session: CompanySession | None = None
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)

        def add(icon: str, tip: str, slot) -> None:
            row.addWidget(
                theme.tool_button(icon, tip, lambda: self._session and slot(self._session))
            )

        add("back", "Lùi (Alt+←)", lambda s: s.view.back())
        add("forward", "Tiến (Alt+→)", lambda s: s.view.forward())
        add("refresh", "Tải lại (F5)", lambda s: s.view.reload())
        add("home", "Về trang chủ mypage", lambda s: s.go_home())

        address = QFrame(objectName="address")
        address.setFixedHeight(30)
        inside = QHBoxLayout(address)
        inside.setContentsMargins(10, 0, 10, 0)
        inside.setSpacing(8)
        self._lock = QLabel()
        self._host = QLabel()
        self._title = theme.ElidedLabel(name="muted")
        inside.addWidget(self._lock)
        inside.addWidget(self._host)
        inside.addWidget(self._title, 1)
        row.addSpacing(6)
        row.addWidget(address, 1)
        row.addSpacing(6)

        self.fit_button = theme.tool_button("fit", "Thu nhỏ trang cho vừa bề ngang")
        self.fit_button.setCheckable(True)
        row.addWidget(self.fit_button)
        add(
            "external",
            "Mở bằng trình duyệt ngoài",
            lambda s: QDesktopServices.openUrl(s.view.url()),
        )
        login = theme.tool_button("key", "Đăng nhập")
        login.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(login)
        menu.addAction("Điền ID và mật khẩu, tôi tự bấm").triggered.connect(
            lambda: self._session and self._session.fill_only()
        )
        menu.addAction("Cho app thử đăng nhập lại").triggered.connect(
            lambda: self.retry_login.emit()
        )
        login.setMenu(menu)
        row.addWidget(login)
        form = theme.tool_button("person", "Form đăng ký")
        form.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.form_menu = QMenu(form)
        for text, slot in (
            ("Điền hồ sơ vào trang này", lambda s: s.fill_person()),
            ("Mở link đăng ký trong email...", self.ask_link),
            ("Lưu mẫu form này", lambda s: s.save_form()),
        ):
            self.form_menu.addAction(text).triggered.connect(
                lambda _=False, slot=slot: self._session and slot(self._session)
            )
        form.setMenu(self.form_menu)
        row.addWidget(form)
        more = theme.tool_button("more", "Tùy chọn cho công ty này")
        more.clicked.connect(
            lambda _=False: self.menu_requested.emit(more.mapToGlobal(more.rect().bottomLeft()))
        )
        row.addWidget(more)
        theme.notifier.changed.connect(self.show_address)

    def ask_link(self, session: CompanySession) -> None:
        ask_link(self, session)

    def set_session(self, session: CompanySession | None) -> None:
        self._session = session
        self.setVisible(session is not None)
        self.show_address()

    def show_address(self) -> None:
        if self._session is None:
            return
        view = self._session.view
        secure = view.url().scheme() == "https"
        icon = theme.icon("lock" if secure else "warning", "muted" if secure else "danger")
        self._lock.setPixmap(icon.pixmap(13, 13))
        self._host.setText(view.url().host())
        self._title.setText(view.title())
