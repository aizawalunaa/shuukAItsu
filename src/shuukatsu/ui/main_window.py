"""Cửa sổ chính: công ty bên trái, web hoặc trang của app ở giữa, AI bên phải.

File này dựng giao diện và nối các phần lại với nhau. Việc mở, đóng trang web của từng công ty nằm ở
session_host.py.
"""

from PySide6.QtCore import QByteArray, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from .. import errors, scan
from ..store import Store, now
from . import theme
from .ai_panel import AIPanel
from .answers import AnswersPage
from .dashboard import Dashboard
from .export import export_calendar
from .person_page import PersonPage
from .register_page import RegisterBar, RegisterPage
from .session_host import MAX_OPEN as MAX_OPEN
from .session_host import SessionHost
from .settings import SettingsPage
from .sidebar import Sidebar
from .web_bar import WebBar
from .widgets import Banner, EmptyPage, FindBar, OpeningPage, Toast

BAR_HEIGHT = 46


class MainWindow(SessionHost):
    def __init__(self, store: Store):
        super().__init__(store)
        self.sidebar = Sidebar(store)
        self.sidebar.open_page.connect(self.show_page)
        self.sidebar.open_account.connect(self.open_account)
        self.sidebar.menu_requested.connect(self._show_list_menu)
        self.sidebar.add_account.connect(self.accounts.add)
        self.sidebar.import_accounts.connect(self.accounts.import_excel)

        self.ai = AIPanel(store)
        self.ai.setMinimumWidth(280)
        self.ai.updated.connect(self._refresh)
        self.ai.close_requested.connect(lambda: self.ai_toggle.setChecked(False))

        self.splitter = QSplitter()
        self.splitter.setHandleWidth(1)
        self.splitter.addWidget(self.sidebar)
        self.splitter.addWidget(self._make_center())
        self.splitter.addWidget(self.ai)
        side, ai = (220, 290) if self.width() < 1300 else (270, 370)  # hẹp thì nhường cho web
        self.splitter.setSizes([side, self.width() - side - ai, ai])
        self._ai_width = ai
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setStretchFactor(2, 0)
        self.splitter.setChildrenCollapsible(False)
        self.setCentralWidget(self.splitter)

        self._tidy()
        self._restore_layout()
        self.show_dashboard()
        self._add_shortcuts()
        self.dashboard.setFocus()  # không thì nút đầu tiên bị viền như đang chọn
        self.crashed.connect(self._show_crash)
        theme.notifier.changed.connect(self._refresh)

    # --- dựng khung giữa ---
    def _make_center(self) -> QWidget:
        self.dashboard = Dashboard(self._store, self.updater)
        self.dashboard.open_account.connect(self.open_account)
        self.dashboard.add_event.connect(self._add_event)
        self.dashboard.changed.connect(self.reload_list)
        self.dashboard.export.connect(lambda: export_calendar(self, self._store))
        self.dashboard.update_all.connect(lambda: self._update_all())
        self.answers = AnswersPage(self._store)
        self.person = PersonPage(self._store)
        self.register = RegisterPage(self._store)
        # Dòng công ty có thể bị vẽ lại ngay trong cú bấm, nên chờ xử lý xong cú bấm đã
        later = Qt.ConnectionType.QueuedConnection
        self.register.start.connect(self._start_registering)
        self.register.resume.connect(self.open_account)
        self.register.finish.connect(self._finish_registering, later)
        self.register.drop.connect(self._drop_registering, later)
        self.register.open_person.connect(lambda: self.show_page("person"))
        self.settings = SettingsPage(self._store)
        self.settings.restore_requested.connect(self._confirm_restore)
        self.empty = EmptyPage()
        self.empty.add_url.connect(lambda: self.accounts.edit(self._shown_id))
        self.opening = OpeningPage()
        self.opening.skip.connect(self._reveal_web)
        own = (self.dashboard, self.answers, self.person, self.register, self.settings)
        for page in (*own, self.empty, self.opening):
            self.stack.addWidget(page)
        self._add_warm_view()

        self.progress = QProgressBar(textVisible=False)
        self.progress.setFixedHeight(2)
        self.banner = Banner()
        self.crash_banner = Banner("Mở file lỗi", self._open_log)

        center = QWidget(objectName="center")
        center.setMinimumWidth(420)
        center.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        layout = QVBoxLayout(center)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._make_bar())
        layout.addWidget(self.progress)
        layout.addWidget(self.crash_banner)
        layout.addWidget(self.banner)
        self.register_bar = RegisterBar()
        self.register_bar.fill.connect(lambda: self._current and self._current.fill_person())
        self.register_bar.save.connect(lambda: self._current and self._current.save_form())
        self.register_bar.open_link.connect(
            lambda: self._current and self.web_bar.ask_link(self._current)
        )
        self.register_bar.finish.connect(
            lambda: self._current and self._finish_registering(self._current.account_id)
        )
        layout.addWidget(self.register_bar)
        self.find_bar = FindBar()
        layout.addWidget(self.find_bar)
        layout.addWidget(self.stack, 1)
        self.toast = Toast(center)
        self.dashboard.said.connect(lambda text, undo: self.toast.say(text, "Hoàn tác", undo))
        return center

    def _make_bar(self) -> QWidget:
        """Thanh trên khung giữa. Các nút của trang web chỉ hiện khi đang mở một công ty."""
        self.web_bar = WebBar()
        self.web_bar.fit_button.setChecked(self._store.get_setting("fit_width", "1") == "1")
        self.web_bar.fit_button.toggled.connect(self._set_fit)
        self.web_bar.retry_login.connect(self._retry_login)
        self.web_bar.menu_requested.connect(
            lambda position: self.accounts.show_menu(self._shown_id, position)
        )
        self.bar_title = QLabel(objectName="barTitle")
        self.ai_toggle = theme.tool_button("chat", "Ẩn hoặc hiện ngăn AI (Ctrl+J)")
        self.ai_toggle.setCheckable(True)
        self.ai_toggle.setChecked(True)
        self.ai_toggle.toggled.connect(lambda _on: self._fit_ai())
        self.ai_toggle.toggled.connect(lambda _on: self._current and self._show_news())

        bar = QWidget(objectName="bar")
        bar.setFixedHeight(BAR_HEIGHT)
        bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(12, 0, 8, 0)
        layout.addWidget(self.web_bar, 1)
        layout.addWidget(self.bar_title, 1)
        layout.addWidget(self.ai_toggle)
        return bar

    # --- bố cục được nhớ giữa các lần mở ---
    def _restore_layout(self) -> None:
        def load(key: str) -> QByteArray:
            return QByteArray.fromBase64(self._store.get_setting(key).encode("ascii"))

        self.restoreGeometry(load("window_geometry"))
        self.splitter.resize(self.size())  # chưa dàn trang thì các số đã lưu bị thu nhỏ theo
        self.splitter.restoreState(load("splitter"))
        saved = int(self._store.get_setting("ai_width") or 0)
        side, center, ai = self.splitter.sizes()
        self._ai_width = saved or ai or self._ai_width
        self.splitter.setSizes([side, center + ai - self._ai_width, self._ai_width])
        self.ai_toggle.setChecked(self._store.get_setting("ai_open", "1") == "1")

    def _save_layout(self) -> None:
        for key, value in (
            ("window_geometry", self.saveGeometry()),
            ("splitter", self.splitter.saveState()),
        ):
            self._store.set_setting(key, bytes(value.toBase64()).decode("ascii"))
        width = self.splitter.sizes()[2] or self._ai_width
        self._store.set_setting("ai_width", str(width))
        self._store.set_setting("ai_open", "1" if self.ai_toggle.isChecked() else "0")

    def _fit_ai(self) -> None:
        """Ngăn AI chỉ có việc khi đang mở một công ty, trang của app thì được dùng hết bề ngang."""
        company = self._current is not None
        show = company and self.ai_toggle.isChecked()
        self.ai_toggle.setVisible(company)
        if show == self.ai.isVisibleTo(self.splitter):
            return
        side, center, ai = self.splitter.sizes()
        if not show:
            self._ai_width = ai or self._ai_width
        self.ai.setVisible(show)
        # Nếu để QSplitter tự chia lại thì cột công ty cũng bị rộng hẹp theo
        width = self._ai_width if show else 0
        self.splitter.setSizes([side, max(420, center + ai - width), width])

    def _add_shortcuts(self) -> None:
        def web(slot):
            return lambda: self._current and slot(self._current)

        for keys, slot in (
            ("Ctrl+K", self.sidebar.focus_search),
            ("Ctrl+1", self.show_dashboard),
            ("Ctrl+2", lambda: self.show_page("answers")),
            ("Ctrl+3", lambda: self.show_page("person")),
            ("Ctrl+4", lambda: self.show_page("register")),
            ("Ctrl+,", lambda: self.show_page("settings")),
            ("Ctrl+J", web(lambda _s: self.ai_toggle.toggle())),
            ("Ctrl+F", web(lambda s: self.find_bar.open_for(s.view))),
            ("F5", web(lambda s: s.view.reload())),
            ("Ctrl+R", web(lambda s: s.view.reload())),
            ("Alt+Left", web(lambda s: s.view.back())),
            ("Alt+Right", web(lambda s: s.view.forward())),
        ):
            QShortcut(QKeySequence(keys), self).activated.connect(slot)

    # --- các trang của app ---
    def reload_list(self) -> None:
        self.sidebar.refresh(self._shown_id)

    def _refresh(self) -> None:
        self.reload_list()
        self.dashboard.refresh()

    def show_page(self, name: str) -> None:
        page, title = {
            "dashboard": (self.dashboard, "Dashboard"),
            "answers": (self.answers, "Kho ES"),
            "person": (self.person, "Hồ sơ"),
            "register": (self.register, "Đăng ký mới"),
            "settings": (self.settings, "Cài đặt"),
        }[name]
        self._show(page, None, title)
        self.sidebar.mark(name)
        page.refresh()

    def show_dashboard(self) -> None:
        self.show_page("dashboard")

    def _show_empty(self, account_id: int, text: str, need_url: bool = False) -> None:
        self.empty.say(text, need_url)
        self._show(self.empty, account_id, self._store.account(account_id).name)
        self.sidebar.mark("")

    def _show(self, page: QWidget, account_id: int | None, title: str) -> None:
        """Hiện một trang của app (không phải web) ở giữa."""
        self._current = None
        self._shown_id = account_id
        self._opening_timer.stop()
        self.find_bar.close_bar()
        self.stack.setCurrentWidget(page)
        self._fit_ai()
        self.web_bar.set_session(None)
        self.register_bar.hide()
        self.bar_title.setText(title)
        self.bar_title.show()
        self.progress.setValue(0)
        self.banner.say("")
        self.ai.set_session(None)
        self.reload_list()

    def _show_list_menu(self, account_id: int, position) -> None:
        self.accounts.show_menu(account_id, position)
        self.reload_list()  # chuột phải đổi dòng đang chọn, trả về đúng công ty đang mở

    def _show_crash(self, what: str) -> None:
        self.crash_banner.say(
            f"Có lỗi trong app ({what}). App vẫn chạy tiếp, nhưng việc vừa làm có thể chưa xong."
        )

    def _open_log(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(errors.log_path())))

    # --- mở công ty ---
    def open_account(self, account_id: int) -> None:
        if self._current and self._current.account_id == account_id:
            return
        account = self._store.account(account_id)
        self._store.update(account_id, last_viewed=now())
        if not account.url:
            self._show_empty(account_id, f"{account.name} chưa có URL mypage.", need_url=True)
            return
        try:
            session = self._find_or_open(account_id)
        except Exception as error:  # lỗi ở một site không được làm hỏng app
            self._show_empty(account_id, f"Không mở được {account.name}: {type(error).__name__}")
            return
        session.show_to_user()
        self._current = session
        self._shown_id = account_id
        self.find_bar.close_bar()
        self._opening_timer.stop()
        if session.is_ready:
            self.stack.setCurrentWidget(session.view)
        else:
            self.opening.show_account(account.name, account_id)
            self.opening.say(session.last_message)
            self.stack.setCurrentWidget(self.opening)
            self._opening_timer.start()
        self._fit_ai()
        self.bar_title.hide()
        self.web_bar.set_session(session)
        self.register_bar.setVisible(session.registering)
        self.register_bar.show_count(scan.count_forms(account_id))
        self.sidebar.mark("")
        self.progress.setValue(0)
        self.banner.say(session.last_message)
        self.ai.set_session(session)
        self._show_news()
        self.reload_list()
        self._close_spare(session)

    def _drop_registering(self, account_id: int) -> None:
        self.accounts.confirm_delete(account_id)
        self.register.refresh()

    def _reveal_web(self) -> None:
        self._opening_timer.stop()
        if self._current and self.stack.currentWidget() is self.opening:
            self.stack.setCurrentWidget(self._current.view)
            self._current.view.setFocus()

    def _show_progress(self) -> None:
        self.dashboard.show_progress()

    def _on_sampled(self, count: int) -> None:
        self.register_bar.show_count(count)

    def _on_address(self) -> None:
        self.web_bar.show_address()

    def _on_progress(self, percent: int) -> None:
        self.progress.setValue(percent if percent < 100 else 0)

    def _on_message(self, text: str) -> None:
        self.opening.say(text)
        self.banner.say(text)

    def _show_news(self) -> None:
        if not self.ai_toggle.isChecked():
            return  # để dành tới khi ngăn AI được mở
        if news := self._store.take_news(self._current.account_id):
            self.ai.show_news(self._current.account_id, news)
            self.reload_list()

    def _on_updated(self) -> None:
        self._refresh()
        if self.stack.currentWidget() is not self.dashboard and self.updater.outcomes:
            text = f"Đã cập nhật {len(self.updater.outcomes)} công ty."
            self.toast.say(text, "Xem", self.show_dashboard)

    def closeEvent(self, event) -> None:
        self._save_layout()
        self.person.flush()
        theme.notifier.changed.disconnect(self._refresh)
        self.updater.shutdown()
        self.ai.shutdown()
        self.settings.shutdown()
        self._close_all()
        super().closeEvent(event)
