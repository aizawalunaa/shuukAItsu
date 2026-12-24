"""Cột trái: các trang của app và danh sách công ty."""

from datetime import datetime

from PySide6.QtCore import QEvent, QPoint, Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..store import Event, Store
from ..view import View
from . import theme
from .company_list import ID_ROLE, CompanyList
from .dashboard import due_soon


def _padded(*widgets, right: int = 8) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setContentsMargins(8, 0, right, 0)
    row.setSpacing(4)
    for widget in widgets:
        row.addWidget(widget)
    return row


class _NavButton(QPushButton):
    """Chỉ hiện viền focus khi đi bằng phím, vì Qt hay tự chuyển focus về đây."""

    def _mark(self, on: bool) -> None:
        self.setProperty("keyboard", on)
        self.style().unpolish(self)
        self.style().polish(self)

    def focusInEvent(self, event) -> None:
        super().focusInEvent(event)
        keys = (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason)
        self._mark(event.reason() in keys)

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        self._mark(False)


class Sidebar(QWidget):
    open_page = Signal(str)  # "dashboard", "answers", "person", "register", "settings"
    open_account = Signal(int)
    menu_requested = Signal(int, QPoint)
    add_account = Signal()
    import_accounts = Signal()

    def __init__(self, store: Store):
        super().__init__(objectName="side")
        self._store = store
        self.setMinimumWidth(200)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.pages = {
            "dashboard": self._page_button("dashboard", "Dashboard", "dashboard"),
            "answers": self._page_button("answers", "Kho ES", "notes"),
            "person": self._page_button("person", "Hồ sơ", "person"),
            "register": self._page_button("register", "Đăng ký mới", "edit"),
            "settings": self._page_button("settings", "Cài đặt", "settings"),
        }
        self.badge = QLabel(objectName="badge", toolTip="Số việc trong 7 ngày tới")
        inside = QHBoxLayout(self.pages["dashboard"])
        inside.setContentsMargins(0, 0, 10, 0)
        inside.addStretch()
        inside.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignVCenter)

        self.search = QLineEdit(placeholderText="Tìm công ty (Ctrl+K)", clearButtonEnabled=True)
        self._search_icon = self.search.addAction(
            theme.icon("search", "side_muted"), QLineEdit.ActionPosition.LeadingPosition
        )
        theme.notifier.changed.connect(self._paint)
        self.list = CompanyList()
        self.search.textChanged.connect(self.list.filter)
        self.search.returnPressed.connect(self._open_first)
        self.search.installEventFilter(self)
        self.list.customContextMenuRequested.connect(self._show_menu)
        self.list.itemClicked.connect(lambda item: self.open_account.emit(item.data(ID_ROLE)))
        self.list.itemActivated.connect(lambda item: self.open_account.emit(item.data(ID_ROLE)))

        title = QLabel("Công ty", objectName="section")
        title.setContentsMargins(8, 0, 0, 0)
        header = _padded(title)
        header.addStretch()
        header.addWidget(self._tool("add", "Thêm công ty đã có tài khoản", self.add_account))
        header.addWidget(self._tool("import", "Import từ Excel", self.import_accounts))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 10)
        layout.setSpacing(8)
        layout.addLayout(self._masthead())
        layout.addLayout(_padded(self.pages["dashboard"], right=0))  # chạm mép: tab nối với trang
        layout.addLayout(_padded(self.pages["answers"], right=0))
        layout.addLayout(_padded(self.pages["person"], right=0))
        layout.addLayout(_padded(self.pages["register"], right=0))
        layout.addSpacing(6)
        layout.addLayout(header)
        layout.addLayout(_padded(self.search))
        layout.addWidget(self.list, 1)
        layout.addLayout(_padded(self.pages["settings"], right=0))

    @staticmethod
    def _masthead() -> QHBoxLayout:
        row = QHBoxLayout()
        row.setContentsMargins(18, 10, 8, 6)
        row.setSpacing(8)
        row.addWidget(QLabel("就活", objectName="mark"), 0, Qt.AlignmentFlag.AlignBaseline)
        row.addWidget(QLabel("shuukatsu", objectName="markName"), 0, Qt.AlignmentFlag.AlignBaseline)
        row.addStretch()
        return row

    @staticmethod
    def _tool(icon: str, tip: str, signal) -> QToolButton:
        return theme.tool_button(icon, tip, signal.emit, "side_text")

    def _page_button(self, page: str, text: str, icon: str) -> QPushButton:
        button = _NavButton(f"  {text}", objectName="nav", checkable=True)
        theme.set_icon(button, icon, "side_text")
        button.setMinimumHeight(38)
        button.setFocusPolicy(Qt.FocusPolicy.TabFocus)  # bấm chuột thì đã có tab đang chọn
        button.clicked.connect(lambda _=False: self.open_page.emit(page))
        return button

    def _paint(self) -> None:
        self._search_icon.setIcon(theme.icon("search", "side_muted"))

    def focus_search(self) -> None:
        self.search.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.search.selectAll()

    def _open_first(self) -> None:
        """Gõ vài chữ rồi Enter là mở luôn công ty khớp đầu tiên."""
        first = self.list.first_shown()
        if first is not None and self.search.text().strip():
            self.search.clear()
            self.open_account.emit(first.data(ID_ROLE))

    def eventFilter(self, _search, event) -> bool:
        if event.type() != QEvent.Type.KeyPress:
            return False
        if event.key() == Qt.Key.Key_Escape:
            self.search.clear()
            self.list.setFocus()
            return True
        if event.key() == Qt.Key.Key_Down and (first := self.list.first_shown()):
            self.list.setCurrentItem(first)
            self.list.setFocus()
            return True
        return False

    def _show_menu(self, position: QPoint) -> None:
        if item := self.list.itemAt(position):
            where = self.list.viewport().mapToGlobal(position)
            self.menu_requested.emit(item.data(ID_ROLE), where)

    def mark(self, page: str) -> None:
        """Đánh dấu trang đang mở. Rỗng là đang mở một công ty."""
        for name, button in self.pages.items():
            button.setChecked(name == page)
            icon, _role = button.property("glyph")
            theme.set_icon(button, icon, "text" if name == page else "side_text")

    def refresh(self, shown_id: int | None) -> None:
        moment = datetime.now()
        view = View.load(self._store)
        events = [
            e
            for e in self._store.events()
            if e.status == "open" and e.when() >= moment and view.in_track(e)
        ]
        upcoming: dict[int, Event] = {}
        for event in events:
            upcoming.setdefault(event.account_id, event)  # events đã xếp theo thời gian
        news = self._store.unread_news()
        self.list.show_accounts(self._store.accounts(), upcoming, news, shown_id)
        self.list.filter(self.search.text())
        soon = due_soon([e for e in events if view.shows(e)], moment)
        self.badge.setText(str(soon))
        self.badge.setVisible(soon > 0)
