"""Khung web: mỗi công ty một profile (cookie riêng) và một luồng đăng nhập riêng."""

from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from PySide6.QtCore import QEvent, QObject, QTimer, QUrl, Signal
from PySide6.QtWebEngineCore import (
    QWebEngineDownloadRequest,
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineScript,
    QWebEngineSettings,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QFileDialog, QMessageBox

from .. import autofill, autologin, mailbox, person, scan, vault
from ..adapters import find_adapter
from ..ai import Page
from ..autologin import Action, LoginFlow, origin_of
from ..i18n import t
from ..paths import profile_dir
from ..redact import redact
from ..store import Store
from .ai_job import hidden_words, secrets_of

WORLD = QWebEngineScript.ScriptWorldId.ApplicationWorld.value  # tách khỏi script của trang
RESULT_TIMEOUT_MS = 20_000
MAX_VISITED = 15
WATCH_MS = 1000
ENTER_MS = 10_000  # chờ trang mypage mở ra sau khi bấm link vào mypage
SETTLE_MS = 1500  # chờ phần trang được dựng bằng JavaScript
MIN_ZOOM = 0.5  # nhỏ hơn nữa thì không đọc nổi
WIDTH_SCRIPT = """JSON.stringify([
  document.documentElement.clientWidth,
  Math.max(document.documentElement.scrollWidth, document.body ? document.body.scrollWidth : 0)
])"""

# Lấy cả text trong frame cùng nguồn: vài mypage cũ dựng bằng frame
TEXT_SCRIPT = """(function read(doc) {
  let text = doc.body ? doc.body.innerText : "";
  for (const frame of doc.querySelectorAll("iframe, frame")) {
    try { if (frame.contentDocument) text += "\\n" + read(frame.contentDocument); } catch (e) {}
  }
  return text;
})(document)"""


def make_profile(account_id: int, parent: QObject) -> QWebEngineProfile:
    """Chỉ tạo một lần cho mỗi công ty: hai profile chung một thư mục cookie sẽ làm trang treo."""
    folder = profile_dir(account_id)
    profile = QWebEngineProfile(f"account-{account_id}", parent)
    profile.setPersistentStoragePath(str(folder))
    profile.setCachePath(str(folder / "cache"))
    profile.setPersistentCookiesPolicy(
        QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies
    )
    # Chromium tự tắt hiệu ứng này khi Windows tắt ảnh động
    profile.settings().setAttribute(QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, True)
    return profile


class _Page(QWebEnginePage):
    def __init__(self, session: "CompanySession", parent: QObject):
        super().__init__(session.profile, parent)
        self._session = session

    def createWindow(self, _type):
        return self._session.open_popup().page()

    def acceptNavigationRequest(self, url, kind, is_main_frame) -> bool:
        if is_main_frame and kind == QWebEnginePage.NavigationType.NavigationTypeLinkClicked:
            self._session.on_link_clicked()
        return super().acceptNavigationRequest(url, kind, is_main_frame)

    # Lúc app tự đọc thì không ai trả lời hộp thoại. Hỏi có chắc không thì luôn là không.
    def javaScriptAlert(self, origin, text) -> None:
        if not self._session.unattended():
            with self._session.asking_user():
                super().javaScriptAlert(origin, text)

    def javaScriptConfirm(self, origin, text) -> bool:
        if self._session.unattended():
            return False
        with self._session.asking_user():
            return super().javaScriptConfirm(origin, text)

    def javaScriptConsoleMessage(self, *_args):
        pass  # không đưa log của trang web ra console: có thể chứa dữ liệu cá nhân


class CompanySession(QObject):
    """Trình duyệt của một công ty trong lúc app đang mở."""

    message = Signal(str)
    ready = Signal()  # lần mở đầu tiên đã xong phần tự đăng nhập, có trang để người dùng xem
    sampled = Signal(int)  # vừa lưu mẫu form, công ty này có bao nhiêu mẫu
    top_page = Signal(object)  # Page: trang đầu mypage sau khi đăng nhập, đã ghi vào store

    def __init__(
        self,
        store: Store,
        account_id: int,
        profile: QWebEngineProfile,
        parent: QObject,
        background: bool = False,
    ):
        super().__init__(parent)
        self._store = store
        self.account_id = account_id
        account = store.account(account_id)
        self.home_url = account.url
        self.registering = account.registering  # đang tạo tài khoản: không tự đăng nhập
        self.login_url = ""  # trang login gặp trong lúc đăng ký
        self.last_message = ""
        self.visited: dict[str, Page] = {}
        self._popups: list[QWebEngineView] = []
        self._brake = autofill.Brake()
        self._to_fill = False  # trang vừa tải xong, chưa thử điền hồ sơ
        self._in_form = False  # đang giữa một form đăng ký nhiều trang
        self._past: bool | None = None  # form đang hỏi 出身大学, hay trường đang học
        self.background = background  # mở bởi "Cập nhật tất cả", người dùng chưa nhìn thấy
        self.closed = False
        self.is_ready = False
        self._reading = False  # app đang tự đọc hộp thư trong khung này
        self.asking = 0  # số hộp thoại của trang đang chờ người dùng trả lời
        self._top_url = ""
        self._want_top = False
        self._entered = False  # đã thử vào mypage từ trang site để lại sau khi đăng nhập
        self._entering = QTimer(self, singleShot=True, interval=ENTER_MS)
        self._entering.timeout.connect(self._probe)  # không vào được thì đọc trang đang mở
        self._settle = QTimer(self, singleShot=True, interval=SETTLE_MS)
        self._settle.timeout.connect(self._read_top)
        self._fit = QTimer(self, singleShot=True, interval=250)
        self._fit.timeout.connect(self._measure)
        self._trial: tuple[float, int] | None = None  # cỡ và bề rộng trang trước khi thử thu nhỏ
        self._can_fit = True

        self.profile = profile
        self.profile.downloadRequested.connect(self._on_download)

        self.view = QWebEngineView()
        self.view.setPage(_Page(self, self.view))
        self.view.loadFinished.connect(self._on_loaded)
        if background:  # khung mặc định hẹp nên nhiều trang chuyển sang kiểu điện thoại, giấu menu
            self.view.resize(1280, 900)
        self.view.installEventFilter(self)
        self.view.renderProcessTerminated.connect(self._on_crash)

        self.flow = LoginFlow(
            account.url, account.login_fails, account.terms_ok, self._credentials() is not None
        )
        self._timer = QTimer(self, singleShot=True, interval=RESULT_TIMEOUT_MS)
        self._timer.timeout.connect(self._probe)
        # Có trang không bao giờ báo tải xong, hoặc hiện form muộn: khi đang đăng ký thì tự nhìn lại
        self._late: set[QWebEngineView] = set()
        self._watch = QTimer(self, interval=WATCH_MS)
        self._watch.timeout.connect(self._look_for_form)
        if self.registering:
            self._watch.start()

    # --- điều khiển ---
    def go_home(self) -> None:
        self.flow.on_home()
        self._want_top = True
        self._entered = False
        self._entering.stop()
        self._top_url = ""
        self.view.load(QUrl(self.home_url))

    def retry_login(self) -> None:
        self.flow.retry()
        self._save_flow()
        self.go_home()

    def fill_only(self) -> None:
        """Người dùng yêu cầu điền ID, mật khẩu. Không bấm nút nào."""
        url = self.view.url().toString()
        origin = origin_of(url)
        if not origin.startswith("https://"):
            self._say("Trang này không phải https nên app không điền mật khẩu.")
            return
        if origin != origin_of(self.home_url):
            answer = QMessageBox.question(
                self.view,
                t("Địa chỉ khác với URL đã lưu"),
                t(
                    "Trang đang mở là {origin}, khác với {saved}.\n"
                    "Bạn có chắc muốn điền ID và mật khẩu vào trang này không?",
                    origin=origin,
                    saved=origin_of(self.home_url),
                ),
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self._act(Action.FILL, url)

    def unattended(self) -> bool:
        return self.background or self._reading

    @contextmanager
    def asking_user(self):
        self.asking += 1
        try:
            yield
        finally:
            self.asking -= 1

    def front_view(self) -> QWebEngineView:
        """Khung người dùng đang nhìn: cửa sổ con mở sau cùng, không có thì là khung chính."""
        return self._open_views()[-1]

    def at_rest(self) -> bool:
        """Đã xong phần tự đăng nhập và không còn khung nào đang tải."""
        busy = self.flow.pending or self._entering.isActive()
        return (
            self.is_ready and not busy and not any(v.page().isLoading() for v in self._open_views())
        )

    def set_reading(self, on: bool) -> None:
        self._reading = on
        self.view.setEnabled(not on)  # để cú bấm của người dùng không chen vào giữa

    def popups(self) -> list[QWebEngineView]:
        """Cửa sổ con mở ra từ lúc bắt đầu đọc hộp thư."""
        return [view for view in self._popups if view.property("reading")]

    def drop_popups(self) -> int:
        views = self.popups()
        for view in views:
            self._popups.remove(view)
            view.close()
            view.page().deleteLater()
            view.deleteLater()
        return len(views)

    def show_to_user(self) -> None:
        self.background = False
        for popup in self._popups:
            if not popup.property("reading"):
                popup.show()

    def close(self) -> None:
        self.closed = True
        for timer in (self._timer, self._settle, self._fit, self._watch, self._entering):
            timer.stop()
        self.profile.downloadRequested.disconnect(self._on_download)
        for view in [*self._popups, self.view]:
            view.close()
            view.page().deleteLater()
            view.deleteLater()
        self._popups.clear()
        self.deleteLater()

    # --- cửa sổ con, tải file, sự cố ---
    def open_popup(self) -> QWebEngineView:
        view = QWebEngineView()
        view.setPage(_Page(self, view))
        view.resize(1000, 760)
        view.titleChanged.connect(view.setWindowTitle)
        view.loadFinished.connect(lambda ok: ok and self._on_popup_loaded(view))
        view.page().windowCloseRequested.connect(view.close)
        view.setProperty("reading", self._reading)
        self._popups.append(view)
        if not self.unattended():
            view.show()
        return view

    def _on_popup_loaded(self, view: QWebEngineView) -> None:
        self._remember(view)
        self._auto_fill(view)

    def _on_download(self, request: QWebEngineDownloadRequest) -> None:
        if self.unattended():
            request.cancel()
            return
        start = Path.home() / "Downloads" / Path(request.downloadFileName()).name
        target, _ = QFileDialog.getSaveFileName(self.view, t("Lưu file"), str(start))
        if not target:
            request.cancel()
            return
        request.setDownloadDirectory(str(Path(target).parent))
        request.setDownloadFileName(Path(target).name)
        request.accept()

    def _on_crash(self, *_args) -> None:
        self._timer.stop()
        self._say("Trang này bị sự cố. Bấm tải lại để mở lại, các công ty khác không bị ảnh hưởng.")

    # --- đăng nhập ---
    def _credentials(self) -> tuple[str, str] | None:
        login_id = self._store.account(self.account_id).login_id
        password = vault.get_password(self.account_id)
        return (login_id, password) if login_id and password else None

    def _say(self, text: str) -> None:
        self.last_message = text
        self.message.emit(text)

    def _on_loaded(self, ok: bool) -> None:
        self._timer.stop()
        if not ok:
            self.set_ready()
            self._say(
                "Trang chưa tải xong. Nếu không thấy nội dung, kiểm tra mạng rồi bấm tải lại."
            )
            return
        self._say("")
        self._to_fill = True
        self._fit.start()
        self._probe()

    def _probe(self) -> None:
        url = self.view.url().toString()
        if not url.startswith("http"):
            return
        script = autologin.probe_script(find_adapter(url))
        self.view.page().runJavaScript(script, WORLD, lambda result: self._on_probe(url, result))

    def _on_probe(self, url: str, result: object) -> None:
        probe = autologin.parse_result(result)
        if probe is None or self.view.url().toString() != url:
            return
        if self.registering:
            self._on_register_page(url, probe)
            return
        step = self.flow.on_page(url, probe)
        self._save_flow()
        if step.message:
            self._say(step.message)
        if step.action is not Action.NONE:
            self._act(step.action, url)
        if step.action is not Action.SUBMIT:
            self.set_ready()
        if self._to_fill and step.action is Action.NONE:
            self._to_fill = False
            self._auto_fill(self.view)
        if probe.get("state") == "other":
            if self._want_top and self.flow.logged_in and self._enter_mypage(url):
                return
            self._remember(self.view)
            if self._want_top and self.flow.logged_in:
                self._settle.start()

    def _enter_mypage(self, url: str) -> bool:
        """Đăng nhập xong mà site để ở trang tuyển dụng công khai thì bấm link vào mypage.

        True là đang chờ mypage mở ra, chưa phải lúc đọc trang.
        """
        adapter = find_adapter(url)
        if not adapter.enter or urlsplit(url).path.startswith(adapter.inside):
            self._entering.stop()
            return False
        if self._entered:
            return self._entering.isActive()  # có thể qua vài trang trung gian
        self._entered = True
        self._entering.start()

        def done(raw: object) -> None:
            result = autologin.parse_result(raw)
            if result and not result["clicked"] and self._entering.isActive():
                self._entering.stop()
                self._probe()

        script = mailbox.script("enter", label=adapter.enter)
        self.view.page().runJavaScript(script, WORLD, done)
        return True

    def set_ready(self) -> None:
        if not self.is_ready:
            self.is_ready = True
            self.ready.emit()

    def _act(self, action: Action, url: str) -> None:
        credentials = self._credentials()
        if credentials is None:
            self._say("Chưa có login ID hoặc mật khẩu. Bấm Sửa để thêm.")
            return
        script = autologin.act_script(find_adapter(url), action, origin_of(url), *credentials)
        if action is Action.SUBMIT:
            self._timer.start()
        self.view.page().runJavaScript(script, WORLD, lambda r: self._on_acted(action, r))

    def _on_acted(self, action: Action, raw: object) -> None:
        result = autologin.parse_result(raw)
        if result is None:
            return
        if action is Action.SUBMIT and not result.get("clicked"):
            self._timer.stop()
            self.flow.not_submitted()
            self._save_flow()
            self.set_ready()
            self._say("App chưa bấm đăng nhập được. Bạn tự đăng nhập trong khung web.")
        elif action is Action.FILL and not result.get("filled"):
            self._say("Không tìm thấy ô ID và mật khẩu trên trang này.")

    def _save_flow(self) -> None:
        account = self._store.account(self.account_id)
        if (account.login_fails, account.terms_ok) != (self.flow.fails, self.flow.terms_ok):
            self._store.update(
                self.account_id, login_fails=self.flow.fails, terms_ok=self.flow.terms_ok
            )

    # --- điền hồ sơ vào form đăng ký ---
    def _on_register_page(self, url: str, probe: dict) -> None:
        self.set_ready()
        if probe.get("state") == "login":
            self.login_url = url.partition("#")[0]
            self._in_form = False
            self._past = None
            self._say(
                "Đây là trang login. Bấm 新規登録 trên trang để mở form, "
                "hoặc bấm Đăng ký xong nếu bạn đã có ID."
            )
        elif probe.get("loggedIn"):
            self._say("Có vẻ bạn đã vào được mypage. Bấm Đăng ký xong để lưu ID và mật khẩu.")
        self._remember(self.view)
        if self._to_fill:
            self._to_fill = False
            self._auto_fill(self.view)

    def _look_for_form(self) -> None:
        """Điền trang mà loadFinished đã bỏ lỡ. Trang mới thì nhìn hai lần, nhường cách thường."""
        if not self.registering or self.unattended():
            return
        for view in self._open_views():
            view.page().runJavaScript(
                autofill.UNSEEN, WORLD, lambda unseen, view=view: self._on_look(view, unseen)
            )

    def _on_look(self, view: QWebEngineView, unseen: object) -> None:
        if self.closed:
            return
        if not unseen:
            self._late.discard(view)
        elif unseen == "new" and view not in self._late:
            self._late.add(view)
        else:
            self._late.discard(view)
            if view is self.view:
                self._to_fill = True
                self._probe()
            else:
                self._auto_fill(view)

    def _auto_fill(self, view: QWebEngineView) -> None:
        """Trang có phải form đăng ký hay không thì register_page.js quyết định."""
        url = view.url().toString()
        if self.unattended():
            return
        if not autofill.trusted(url, self.home_url):
            if self.registering and not self.last_message:
                self._say("Trang này ở địa chỉ khác với link bạn dán. Đúng form thì bấm Điền lại.")
            view.page().runJavaScript(autofill.LEAVE, WORLD)
            return
        who = person.load(self._store)
        if not who and not self.registering:
            view.page().runJavaScript(autofill.LEAVE, WORLD)
            return

        def fill(names: object) -> None:
            if self.closed or view.url().toString() != url:
                return
            if self._brake.allow(f"{url.partition('?')[0]} {names}"):
                self._fill_person(view, who, by_user=False)
                return
            if self.registering:
                self._say(
                    "Trang này tải lại nhiều lần nên app ngừng tự điền. Cần thì bấm Điền lại."
                )
            view.page().runJavaScript(autofill.LEAVE, WORLD)

        view.page().runJavaScript(autofill.NAMES, WORLD, fill)

    def fill_person(self) -> None:
        """Người dùng yêu cầu điền hồ sơ vào trang đang mở. Không bấm nút nào."""
        url = self.view.url().toString()
        who = person.load(self._store)
        if not who:
            self._say("Chưa có hồ sơ. Mở trang Hồ sơ ở cột trái để nhập.")
        elif not url.startswith("https://"):
            self._say("Trang này không phải https nên app không điền thông tin cá nhân.")
        else:
            for view in self._open_views():
                if view.url().scheme() == "https":
                    self._fill_person(view, who, by_user=True)

    def _open_views(self) -> list[QWebEngineView]:
        """Form đăng ký có thể nằm trong cửa sổ con."""
        return [self.view, *(popup for popup in self._popups if popup.isVisible())]

    def _fill_person(self, view: QWebEngineView, who: dict[str, str], by_user: bool) -> None:
        def done(raw: object) -> None:
            result = autologin.parse_result(raw)
            if self.closed or not result:
                return
            self._in_form = self._in_form or (self.registering and result["form"])
            if result.get("past") is not None:
                self._past = result["past"]
            if by_user or result["form"] or "error" in result:
                self._say(autofill.report(result))
            # Form app không nhận ra mới là mẫu cần nhất, nên chỉ xét số ô
            enough = result["fields"] >= (1 if self._in_form else autofill.LEAST)
            if self.registering and (enough or "error" in result):
                self._save_sample(view)

        sure = by_user or self._in_form
        url = view.url().toString()
        script = autofill.script(who, url, sure, fresh=not by_user, past=self._past)
        view.page().runJavaScript(script, WORLD, done)

    def save_form(self) -> None:
        """Lưu khung của form đang mở để chỉnh app cho đúng. Không có nội dung người dùng điền."""
        for view in self._open_views():
            self._save_sample(view, tell=True)

    def _save_sample(self, view: QWebEngineView, tell: bool = False) -> None:
        secrets = hidden_words(self._store, self._store.account(self.account_id))
        if secrets is None:
            if tell:
                self._say("Không đọc được Credential Manager nên app chưa lưu mẫu form.")
            return
        url = view.url().toString()

        def save(html: object) -> None:
            if not html or self.closed:
                return
            text = scan.hide_links(str(html), person.school_words(person.load(self._store)))
            number = scan.save_form(self.account_id, url, text, secrets)
            self.sampled.emit(scan.count_forms(self.account_id))
            if tell:
                self._say(f"Đã lưu mẫu form số {number} của công ty này.")

        view.page().runJavaScript(scan.script(), WORLD, save)

    def open_link(self, url: str) -> None:
        """Mở link người dùng dán vào, thường là link đăng ký trong email."""
        self._want_top = False
        self.view.load(QUrl(url))

    # --- trang đầu mypage ---
    def at_top(self) -> bool:
        """Đang đứng yên ở trang đầu, tức là tải lại cũng không mất gì của người dùng."""
        return bool(self._top_url) and self.view.url().toString() == self._top_url

    def on_link_clicked(self) -> None:
        """Người dùng đã đi tiếp thì trang sau không còn là trang đầu."""
        if self.flow.logged_in and not self.flow.pending and not self._entering.isActive():
            self._want_top = False

    def _read_top(self) -> None:
        if self._want_top:
            self.read(self.view, self._on_top)

    def _on_top(self, page: Page) -> None:
        if self.closed or not self._want_top or not page.text.strip():
            return
        self._want_top = False
        self._top_url = page.url
        secrets = secrets_of(self._store.account(self.account_id))
        if secrets is not None:
            self._store.record_top_page(self.account_id, redact(page.text, secrets))
        self.top_page.emit(page)

    # --- thu nhỏ cho vừa khung ---
    def eventFilter(self, _watched, event) -> bool:
        if event.type() == QEvent.Type.Resize and event.size().width() != event.oldSize().width():
            self.refit()
        return False

    def refit(self) -> None:
        """Về cỡ thật rồi đo lại."""
        self.view.setZoomFactor(1.0)
        self._trial, self._can_fit = None, True
        self._fit.start()

    def _measure(self) -> None:
        if self._store.get_setting("fit_width", "1") == "1":
            self.view.page().runJavaScript(WIDTH_SCRIPT, WORLD, self._shrink)

    def _shrink(self, raw: object) -> None:
        """Chỉ thu nhỏ thêm, không phóng lại ở từng trang, để cỡ chữ không nhảy khi bấm link."""
        if self.closed or not (sizes := autologin.parse_result(raw)):
            return
        visible, needed = sizes
        if not visible or needed <= visible + 4:
            self._trial = None
            return
        if self._trial:
            old_zoom, old_needed = self._trial
            self._trial = None
            if needed > old_needed * 1.05:  # trang tự rộng ra theo khung, thu nhỏ vô ích
                self._can_fit = False
                self.view.setZoomFactor(old_zoom)
            return
        zoom = self.view.zoomFactor()
        if self._can_fit and zoom > MIN_ZOOM:
            self._trial = (zoom, needed)
            self.view.setZoomFactor(max(MIN_ZOOM, zoom * visible / needed))
            self._fit.start()

    # --- text cho AI ---
    def _remember(self, view: QWebEngineView) -> None:
        self.read(view, self._store_visited)

    def _store_visited(self, page: Page) -> None:
        self.visited.pop(page.url, None)
        self.visited[page.url] = page
        while len(self.visited) > MAX_VISITED:
            self.visited.pop(next(iter(self.visited)))

    @staticmethod
    def read(view: QWebEngineView, done) -> None:
        title, url = view.title(), view.url().toString()
        view.page().runJavaScript(
            TEXT_SCRIPT, WORLD, lambda text: done(Page(title, url, str(text or "")))
        )

    def read_pages(self, include_visited: bool, done) -> None:
        """Gọi done(danh sách trang), trang đang mở đứng đầu."""

        def finish(current: Page) -> None:
            pages = [current]
            if include_visited:
                pages += [p for url, p in reversed(self.visited.items()) if url != current.url]
            done(pages)

        self.read(self.view, finish)
