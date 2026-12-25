"""Phần chung của cửa sổ app, không vẽ gì: mở, đóng trang web của từng công ty, cập nhật tất cả.

MainWindow (giao diện Qt) và ShellWindow (vỏ HTML) cùng kế thừa lớp này, nên luồng đăng nhập,
đọc thư, đăng ký chạy y như nhau ở cả hai.
"""

from pathlib import Path

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWebEngineCore import QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox, QStackedWidget

from .. import backup, diagnostics, moving, tidy
from ..diagnostics import Code, Step, System
from ..i18n import t
from ..store import Store
from . import theme
from .accounts import AccountActions
from .browser import CompanySession, make_profile
from .dialogs import EventDialog
from .updater import Updater

MAX_OPEN = 6  # số công ty giữ mở cùng lúc, để không ngốn RAM
OPENING_MS = 10_000  # lâu hơn thì cho người dùng xem trang, dù còn dang dở


class SessionHost(QMainWindow):
    """Lớp con phải đặt `self.ai` và viết các hàm ở mục "lớp con tự vẽ"."""

    crashed = Signal(str)  # signal để nhận được cả lỗi từ luồng khác

    def __init__(self, store: Store):
        super().__init__()
        self._store = store
        self._sessions: dict[int, CompanySession] = {}  # xếp theo lần dùng gần nhất
        self._profiles: dict[int, QWebEngineProfile] = {}
        self._current: CompanySession | None = None
        self._shown_id: int | None = None  # công ty đang chọn, kể cả khi chưa có URL
        self.setWindowTitle("shuukatsu")
        screen = self.screen().availableGeometry()
        self.resize(min(1480, screen.width()), min(1000, int(screen.height() * 0.9)))

        self.updater = Updater(store, self._open_for_update, self._release_after_update, self)
        self.updater.changed.connect(lambda: self._show_progress())
        self.updater.account_updated.connect(self._on_account_updated)
        self.updater.finished.connect(self._on_updated)

        self.accounts = AccountActions(store, self)
        self.accounts.changed.connect(self._refresh)
        self.accounts.login_changed.connect(self._reopen)
        self.accounts.deleting.connect(self._close_session)
        self.accounts.deleted.connect(self._on_deleted)
        self.accounts.imported.connect(self._on_imported)
        self.accounts.add_event.connect(self._add_event)

        self._opening_timer = QTimer(self, singleShot=True, interval=OPENING_MS)
        self._opening_timer.timeout.connect(self._reveal_web)
        self.stack = QStackedWidget()

    def _add_warm_view(self) -> None:
        """Khung web đầu tiên làm Windows dựng lại cả cửa sổ, nhìn như nháy tắt rồi bật.

        Tạo sẵn một khung trống trước khi cửa sổ hiện ra thì không còn bị.
        """
        self._warm = QWebEngineView()
        self._warm.setHtml("")
        self.stack.addWidget(self._warm)

    # --- lớp con tự vẽ ---
    def open_account(self, account_id: int) -> None:
        raise NotImplementedError

    def show_dashboard(self) -> None:
        raise NotImplementedError

    def _refresh(self) -> None:
        raise NotImplementedError

    def _show_progress(self) -> None:
        raise NotImplementedError

    def _on_updated(self) -> None:
        raise NotImplementedError

    def _reveal_web(self) -> None:
        raise NotImplementedError

    def _on_message(self, text: str) -> None:
        raise NotImplementedError

    def _on_sampled(self, count: int) -> None:
        raise NotImplementedError

    def _on_address(self) -> None:
        raise NotImplementedError

    def _on_progress(self, percent: int) -> None:
        raise NotImplementedError

    def _show_news(self) -> None:
        raise NotImplementedError

    # --- mở, đóng trang web ---
    def _find_or_open(self, account_id: int) -> CompanySession:
        """Đưa công ty này lên đầu danh sách dùng gần nhất. Mở mới có thể lỗi, người gọi tự bắt."""
        session = self._sessions.pop(account_id, None)
        if session is None:
            session = self._new_session(account_id)
        self._sessions[account_id] = session
        return session

    def _note_not_opened(self, account_id: int, error: Exception) -> None:
        system = System.of(self._store.account(account_id).url)
        diagnostics.failed(system, Step.OPEN_PAGE, Code.OPEN_FAILED, error=error)

    def _close_spare(self, session: CompanySession) -> None:
        # Form đang điền dở thì không đóng: đóng là mất hết
        spare = [i for i, s in self._sessions.items() if s is not session and not s.registering]
        for old in spare[: max(0, len(self._sessions) - MAX_OPEN)]:
            self._close_session(old)

    def _new_session(self, account_id: int, background: bool = False) -> CompanySession:
        if account_id not in self._profiles:
            tidy.trim_cache(account_id, self._number("cache_mb", tidy.USUAL_CACHE_MB))
            self._profiles[account_id] = make_profile(account_id, self)
        session = CompanySession(
            self._store, account_id, self._profiles[account_id], self, background
        )

        def current(slot):
            return lambda *args: slot(*args) if session is self._current else None

        session.message.connect(current(self._on_message))
        session.ready.connect(current(self._reveal_web))
        session.sampled.connect(current(self._on_sampled))
        session.view.urlChanged.connect(current(lambda _url: self._on_address()))
        session.view.titleChanged.connect(current(lambda _title: self._on_address()))
        session.view.loadProgress.connect(current(self._on_progress))
        session.top_page.connect(current(lambda _page: self._show_news()))
        self.stack.addWidget(session.view)
        session.view.resize(self.stack.size())  # trang chưa hiện ra vẫn cần đúng bề ngang
        session.go_home()
        return session

    def _number(self, name: str, usual: int) -> int:
        value = self._store.get_setting(name)
        return int(value) if value.isdigit() else usual

    def _tidy(self) -> None:
        """Gọi một lần khi app mở, trước khi mở trang nào."""
        self.accounts.clean_deleted_profiles()
        tidy.drop_old_scans(self._number("scan_days", tidy.USUAL_SCAN_DAYS))

    def _clear_cache(self) -> None:
        tidy.drop_caches(set(self._profiles))
        for profile in self._profiles.values():
            profile.clearHttpCache()

    def _close_session(self, account_id: int) -> None:
        session = self._sessions.pop(account_id, None)
        if not session:
            return
        if session is self._current:
            self.show_dashboard()
        self.stack.removeWidget(session.view)
        session.close()

    def _close_all(self) -> None:
        for account_id in list(self._sessions):
            self._close_session(account_id)

    def _set_fit(self, on: bool) -> None:
        self._store.set_setting("fit_width", "1" if on else "0")
        for session in self._sessions.values():
            session.refit()

    def _retry_login(self) -> None:
        if not self._current:
            return
        fails = self._store.account(self._current.account_id).login_fails
        if fails:
            answer = QMessageBox.question(
                self,
                t("Thử đăng nhập lại"),
                t(
                    "Lần đăng nhập trước không thành công ({n} lần). Nhiều site khóa tài khoản "
                    "khi sai vài lần liên tiếp.\nBạn đã kiểm tra ID và mật khẩu, và muốn thử lại?",
                    n=fails,
                ),
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self._current.retry_login()

    # --- đăng ký tài khoản mới ---
    def _start_registering(self, name: str, url: str) -> None:
        account_id = self.accounts.start_registering(name, url)
        self._close_session(account_id)  # đang mở dở với link cũ
        self.open_account(account_id)

    def _finish_registering(self, account_id: int) -> None:
        session = self._sessions.get(account_id)
        if self.accounts.finish_registering(account_id, session.login_url if session else ""):
            self.open_account(account_id)

    # --- cập nhật tất cả ---
    def _update_all(self, track: str | None = None, only: int = 0) -> None:
        if self._store.get_setting("update_all_mail_ok") != "1":
            answer = QMessageBox.question(
                self,
                t("Cập nhật tất cả"),
                t(
                    "App sẽ mở lần lượt các công ty, mỗi lúc tối đa hai công ty, tự đăng nhập, "
                    "đọc trang đầu và các thư mới trong hộp thư. Có gì mới thì chữ trên trang và "
                    "trong thư được gửi cho AI để tóm tắt, sau khi lọc mật khẩu và login ID.\n\n"
                    "Thư app mở sẽ thành đã đọc trên mypage. App ghi lại tên các thư đó ở cuối bản "
                    "tóm tắt.\n\n"
                    "Ngoài nút đăng nhập, app chỉ bấm link hộp thư và link tiêu đề thư. Bắt đầu?"
                ),
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            self._store.set_setting("update_all_mail_ok", "1")
        self.updater.start(track, only)

    def _open_for_update(self, account_id: int) -> tuple[CompanySession | None, str]:
        session = self._sessions.get(account_id)
        if session:
            if not session.at_top():
                return None, "Bạn đang mở dở công ty này nên app không động vào."
            session.go_home()
            return session, ""
        try:
            session = self._new_session(account_id, background=True)
        except Exception as error:  # lỗi ở một site không được làm hỏng cả lượt
            self._note_not_opened(account_id, error)
            return None, f"Không mở được: {type(error).__name__}"
        self._sessions[account_id] = session
        return session, ""

    def _release_after_update(self, session: CompanySession) -> None:
        if session.background and self._sessions.get(session.account_id) is session:
            self._close_session(session.account_id)

    def _on_account_updated(self, account_id: int) -> None:
        self.ai.show_last_summary(account_id)
        self._refresh()

    # --- khi tài khoản, sự kiện, dữ liệu thay đổi ---
    def _reopen(self, account_id: int) -> None:
        """Đóng trang web, và mở lại với thông tin mới nếu người dùng đang xem."""
        showing = self._shown_id == account_id
        self._close_session(account_id)
        if showing:
            self.open_account(account_id)

    def _on_deleted(self, account_id: int) -> None:
        self.ai.forget(account_id)
        if self._shown_id == account_id:
            self.show_dashboard()
        else:
            self._refresh()

    def _on_imported(self) -> None:
        self._close_all()
        self._refresh()

    def _add_event(self, account_id: int | None = None) -> None:
        accounts = self._store.accounts()
        if not accounts:
            return
        dialog = EventDialog(self, accounts, account_id)
        if dialog.exec():
            self._store.add_events(dialog.account_id(), [dialog.event_data()])
            self._refresh()

    def _confirm_restore(self, path: Path) -> None:
        if self.updater.running or self.ai.busy():
            text = t("AI đang chạy, bạn đợi xong rồi thử lại.")
            QMessageBox.information(self, t("Khôi phục"), text)
            return
        if not backup.is_good(path):
            text = t("File này hỏng hoặc không phải bản sao lưu.")
            QMessageBox.warning(self, t("Khôi phục"), text)
            return
        answer = QMessageBox.question(
            self,
            t("Khôi phục"),
            t(
                "Thay toàn bộ dữ liệu hiện tại bằng bản {file}?\n"
                "App sao lưu dữ liệu hiện tại trước, nên bạn vẫn quay lại được. "
                "Mật khẩu đã lưu trên máy không bị đổi.",
                file=path.name,
            ),
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.restore(path)

    def _lacks_passwords(self) -> bool:
        try:
            return bool(moving.missing(self._store))
        except Exception:  # không đọc được Credential Manager: trang đầu sẽ nói rõ
            return True

    def restore(self, path: Path) -> None:
        # Chép bản được chọn ra trước: thêm bản sao lưu mới có thể đẩy chính nó khỏi thư mục
        chosen = self._store.path.with_name("restoring.db")
        try:
            backup.copy(path, chosen)
            backup.make(self._store.path)
            self._close_all()
            moving.restore(self._store, chosen)
            if self._lacks_passwords():
                self._store.set_setting("setup", "open")  # trang đầu liệt kê công ty còn thiếu
        finally:
            chosen.unlink(missing_ok=True)
        self.ai.forget_all()
        theme.choose(QApplication.instance(), self._store.get_setting("theme"))
        self.show_dashboard()
