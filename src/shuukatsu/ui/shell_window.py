"""Cửa sổ app với vỏ HTML. Vỏ phủ cả cửa sổ, trang mypage thật nằm đè lên ô vỏ chừa sẵn.

Việc mở mypage, đăng nhập, cập nhật dùng chung với giao diện cũ ở session_host.py. File này chỉ nối
nút bấm trong vỏ với các việc đó, và gửi dữ liệu mới cho vỏ.
"""

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QByteArray, QPoint, QRect, QTimer
from PySide6.QtGui import QDesktopServices, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QVBoxLayout, QWidget

from .. import diagnostics, i18n, report
from ..autologin import LOGGING_IN
from ..i18n import moment, t, translate
from ..labels import TOPICS, TRACKS
from ..store import EVENT_KINDS, EVERYONE, STAGES, Event, Store, now
from ..view import View
from . import language, pages, setup, shell_palette, theme
from .answer_help import AnswerHelp
from .bridge import Bridge
from .browser import CompanySession
from .chat_sessions import ChatSessions
from .drafts import AnswerDraft, PersonDraft
from .export import export_answers, export_calendar, open_google_calendar, open_issue
from .motion import Glide
from .preferences import Preferences
from .session_host import SessionHost
from .shell_view import ShellView, look
from .snapshot import Live, company, company_rows, folders, home, only_host, update_run
from .updater import Outcome
from .web_bar import ask_link
from .widgets import FindBar

QUESTIONS = {  # chữ trên nút: câu gửi cho AI
    "Hạn gần nhất?": "Hạn chót nào gần nhất?",
    "Chuẩn bị gì?": "Tôi cần chuẩn bị gì cho việc sắp tới?",
    "Tình hình chung?": "Tóm tắt ngắn tình hình ở công ty này và việc tôi nên làm tiếp theo.",
}
OVERALL = {  # như trên, khi hỏi về mọi công ty ở Dashboard
    "Tuần này làm gì?": "Tuần này tôi cần làm gì? Xếp theo thứ tự nên làm trước.",
    "Hạn gần nhất?": "Các hạn chót gần nhất của mọi công ty là gì?",
    "Tình hình chung?": "Tóm tắt ngắn tình hình ở mọi công ty: đang ở bước nào, chỗ nào cần chú ý.",
}
PAGES = ("home", "dashboard", "answers", "person", "register", "settings")
CHAT_WIDTH = (280, 360, 720)  # hẹp nhất, mặc định, rộng nhất
SIDE_WIDTH = (200, 264, 480)
GLIDE_MOST = 300  # ms, trang mypage trượt lâu nhất chừng này
SMALLEST = (900, 560)  # nhỏ hơn nữa thì chật, trừ khi màn hình không đủ chỗ
SOON_MS = 100  # việc tự chạy chỉ gửi sang vỏ tối đa 10 lần mỗi giây
STATUS_SAID = {
    "done": "Đã xong",
    "hidden": "Đã ẩn",
    "open": "Chuyển lại thành chưa xong",
}


class ShellWindow(SessionHost):
    def __init__(self, store: Store):
        super().__init__(store)
        self._page = "home"  # một tên trong PAGES, company, hoặc web
        self._topic = ""  # nhóm sự kiện đang xem ở dashboard
        self._problem = ""  # vì sao chưa mở được form đăng ký
        self._margins: tuple[int, int, int, int] | None = None  # ô trống cách mép cửa sổ
        self._opened = False  # người dùng đã thấy trang web, không còn màn hình chờ
        self._percent = 0
        self._fresh: dict[int, list[str]] = {}
        self._solved: set[int] = set()  # đã vào được mypage sau khi lượt cập nhật báo cần xem
        self._kept: dict[int, Outcome] = {}  # của lượt trước, khi cập nhật riêng một công ty
        self._undo = None
        self.chat_open = store.get_setting("ai_open", "1") == "1"

        self.ai = ChatSessions(
            store, self, self._sessions.get, lambda account_id: self._fresh.get(account_id, [])
        )
        self.ai.updated.connect(self._refresh)
        self.ai.changed.connect(self._push_chat)
        self.ai.permit_wanted.connect(self._show_permit)
        self.answer = AnswerDraft(store, self)
        self.answer.saved.connect(self._push_sheet)
        self.answer_help = AnswerHelp(
            store, self.answer, lambda account_id: self._fresh.get(account_id, []), self
        )
        self.answer_help.changed.connect(self._push_sheet)
        self.person = PersonDraft(store, self)
        self.person.saved.connect(self._push_notes)
        self.prefs = Preferences(store, self)
        self.prefs.changed.connect(self._push_sheet)
        self.prefs.changed.connect(self._refresh_soon)  # kết quả Thử AI cũng hiện ở trang đầu
        self.prefs.language_changed.connect(self._on_language)
        self.prefs.said.connect(self.say)
        self.prefs.restore_requested.connect(self._confirm_restore)
        self.prefs.clear_requested.connect(self._clear_cache)
        self.bridge = Bridge(self)
        self.bridge.asked.connect(self._on_asked)

        body = QWidget()
        self.shell = ShellView(self.bridge, body)
        self.slot = self._make_slot(body)
        self.setCentralWidget(body)
        self._tidy()
        self.restoreGeometry(
            QByteArray.fromBase64(store.get_setting("window_geometry").encode("ascii"))
        )
        self._actions = self._make_actions()
        self._add_shortcuts()
        self.crashed.connect(self._show_crash)
        theme.notifier.changed.connect(self._on_look)
        self._closed = False
        self._fitted = False
        self._covered = False  # khung nổi của vỏ đang mở, mypage nằm đè lên nên tạm ẩn
        self._soon = QTimer(self, singleShot=True, interval=SOON_MS)
        self._soon.timeout.connect(self._refresh)
        self._push_words()  # mảnh đầu tiên, để vỏ vẽ các mảnh sau đúng ngôn ngữ
        self._push_page()
        self._refresh()

    # --- phần Qt nằm đè lên vỏ ---
    def _make_slot(self, body: QWidget) -> QWidget:
        """Trang mypage và ô tìm trong trang."""
        self._add_warm_view()
        self.find_bar = FindBar()
        slot = QWidget(body)
        slot.hide()
        layout = QVBoxLayout(slot)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.find_bar)
        layout.addWidget(self.stack, 1)
        self._glide = Glide(slot, shell_palette.easing("ease-move"))
        return slot

    def _replace_find_bar(self) -> None:
        """Ô tìm trong trang là của Qt, chữ được đặt lúc tạo. Đổi ngôn ngữ thì tạo cái mới."""
        old, self.find_bar = self.find_bar, FindBar()
        self.slot.layout().replaceWidget(old, self.find_bar)
        old.deleteLater()

    def _set_slot(self, x: int, y: int, width: int, height: int, time: int) -> None:
        """Vỏ báo ô trống nằm ở đâu, sau khi đã dàn trang và chuyển cảnh xong."""
        body = self.centralWidget().size()
        if self._page != "web":
            return
        if width <= 0 or height <= 0:  # ngăn AI đang phủ hết chỗ
            self._margins = None
            self.slot.hide()
            return
        margins = (x, y, body.width() - x - width, body.height() - y - height)
        if self._glide.running() and margins == self._margins:
            return  # đang trượt tới đúng chỗ này
        self._margins = margins
        self._show_slot(min(time, GLIDE_MOST))

    def _show_slot(self, time: int = 0) -> None:
        if self._page != "web" or self._covered or not self._opened or self._margins is None:
            self.slot.hide()
            return
        left, top, right, bottom = self._margins
        body = self.centralWidget().size()
        width, height = body.width() - left - right, body.height() - top - bottom
        self._glide.go(QRect(left, top, width, height), time)
        if self.slot.isHidden():
            self.slot.show()
            self.slot.raise_()
            self.stack.currentWidget().setFocus()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._fitted:
            self._fitted = True
            self._fit_screen()
            self.windowHandle().screenChanged.connect(lambda _screen: self._fit_screen())

    def _fit_screen(self) -> None:
        """Màn hình nhỏ hoặc phóng to 150%, 200% thì cửa sổ phải thu lại cho vừa, kể cả viền."""
        free, frame = self.screen().availableGeometry(), self.frameGeometry()
        most = free.size() - (frame.size() - self.size())
        self.setMinimumSize(min(SMALLEST[0], most.width()), min(SMALLEST[1], most.height()))
        if self.isMaximized() or self.isFullScreen():
            return
        self.resize(self.size().boundedTo(most))
        frame = self.frameGeometry()
        left = max(free.left(), min(frame.left(), free.right() + 1 - frame.width()))
        top = max(free.top(), min(frame.top(), free.bottom() + 1 - frame.height()))
        self.move(left, top)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        body = self.centralWidget()
        if body is None:
            return
        self.shell.setGeometry(body.rect())
        if not self.slot.isHidden():
            self._show_slot()  # các cột quanh ô trống rộng cố định, nên khỏi chờ vỏ báo lại

    # --- gửi dữ liệu cho vỏ ---
    def _live(self) -> Live:
        outcomes = {**self._kept, **{o.account_id: o for o in self.updater.outcomes}}.values()
        problems = {
            o.account_id: o.text
            for o in outcomes
            if o.attention and o.account_id not in self._solved
        }
        for account_id, session in self._sessions.items():
            if session.last_message and session.last_message != LOGGING_IN:
                problems[account_id] = session.last_message
        states = self.updater.states() if self.updater.running else {}
        return Live(states, problems)

    def _refresh(self) -> None:
        self._soon.stop()  # lần gửi này đã gồm mọi thay đổi đang chờ
        if self._closed:
            return
        self._push_data()
        self._push_sheet()

    def _refresh_soon(self) -> None:
        """Cho việc tự chạy: gộp mọi thay đổi trong SOON_MS. Không đếm lại từ đầu, kẻo chờ mãi."""
        if not self._soon.isActive() and not self._closed:
            self._soon.start()

    def _push_data(self) -> None:
        when, live = datetime.now(), self._live()
        self.bridge.push(
            "list",
            {
                "folders": folders(self._store),
                "rows": company_rows(self._store, live, when),
                "selected": self._shown_id,
            },
        )
        ready = setup.snapshot(self._store, *self.prefs.ai_test())
        self.bridge.push("home", home(self._store, live, when) | {"setup": ready})
        self.bridge.push("update", update_run(self._store, self.updater))
        if self._shown_id is not None:
            self.bridge.push("company", company(self._store, self._shown_id, live, when))

    def _push_words(self) -> None:
        self.bridge.push("words", {"language": i18n.language(), "all": i18n.catalog()})

    def _push_page(self) -> None:
        self.bridge.push("look", look())
        self.bridge.push("page", {"name": self._page, "id": self._shown_id})
        self._push_panel()
        self._push_web()
        self._push_chat()

    def _push_panel(self) -> None:
        width = int(self._store.get_setting("chat_width", str(CHAT_WIDTH[1])))
        side = int(self._store.get_setting("side_width", str(SIDE_WIDTH[1])))
        self.bridge.push("panel", {"open": self.chat_open, "width": width, "side": side})

    def _push_web(self) -> None:
        session = self._current
        if session is None:
            self.bridge.push("web", None)
            return
        url, title = session.view.url(), only_host(session.view.title())
        self.bridge.push(
            "web",
            {
                "id": session.account_id,
                "name": self._store.account(session.account_id).name,
                "host": url.host(),
                "secure": url.scheme() == "https",
                "title": title if title != url.host() else "",
                "message": translate(session.last_message),
                "opened": self._opened,
                "percent": self._percent,
                "registering": session.registering,
                "samples": pages.samples_text(session.account_id) if session.registering else "",
            },
        )

    def _push_chat(self) -> None:
        permit, account_id = self.ai.permit(), self.ai.shown_id()
        real = account_id is not None and account_id != EVERYONE and self._exists(account_id)
        self.bridge.push(
            "chat",
            {
                "ready": self.ai.shown_id() is not None and not self.ai.busy(),
                "busy": self.ai.busy(),
                "hint": self.ai.hint(),
                "canAct": real and bool(self._store.account(account_id).url),
                "permit": permit and {"id": permit.id, "title": permit.title, "why": permit.why},
                "id": self.ai.chat_id(),
                "account": self.ai.shown_id(),
                "onPage": self.ai.session is not None,
                "canAddPages": self.ai.session is not None or self.ai.has_open_pages(),
                "messages": [
                    {"role": m.role, "text": m.text, "caption": only_host(m.caption)}
                    for m in self.ai.messages()
                ],
                "everyone": self.ai.shown_id() == EVERYONE,
                "suggestions": [
                    {"label": t(k), "text": t(v)}
                    for k, v in (OVERALL if self.ai.shown_id() == EVERYONE else QUESTIONS).items()
                ],
                "sessions": [
                    {
                        "id": chat.id,
                        "title": chat.title,
                        "when": moment(chat.updated_at),
                        "busy": chat.id == self.ai.running_chat(),
                    }
                    for chat in self.ai.chats()
                ],
            },
        )

    def _push_sheet(self) -> None:
        """Dữ liệu riêng của trang đang mở. Trang không mở thì khỏi tính."""
        makers = {
            "dashboard": lambda: pages.dashboard(self._store, self._topic, datetime.now()),
            "answers": lambda: pages.answers(self._store, self.answer, self.answer_help),
            "person": lambda: pages.person_form(self.person.values),
            "register": lambda: pages.register(self._store, self._problem),
            "settings": self.prefs.snapshot,
        }
        if make := makers.get(self._page):
            self.bridge.push(self._page, make())

    def _push_notes(self) -> None:
        notes = pages.person_notes(self.person.values)
        self.bridge.push("personNotes", {"notes": notes, "saves": self.person.saves})

    def _on_language(self) -> None:
        """Mọi mảnh đã gửi đều có chữ dịch sẵn bên trong, nên gửi lại hết."""
        self._push_words()
        self._replace_find_bar()
        self._push_data()
        self._push_sheet()
        self._push_page()

    def _on_look(self) -> None:
        self.shell.paint_back()
        self.bridge.push("look", look())

    def say(self, text: str, undo=None) -> None:
        self._undo = undo
        self.bridge.send("toast", {"text": text, "undo": undo is not None})

    # --- vỏ gọi ---
    def _make_actions(self) -> dict:
        return {
            "ready": self._on_ready,
            "slot": self._set_slot,
            "go": self.show_page,
            "open": self.show_company,
            "mypage": self.open_account,
            "menu": self._show_menu,
            "add": self.accounts.add,
            "importExcel": self.accounts.import_excel,
            "edit": self._known(self.accounts.edit),
            "newFolder": self._new_folder,
            "saveFolder": self._save_folder,
            "formClosed": lambda: self._cover(False),
            "folderMenu": self._show_folder_menu,
            "openFolder": self._open_folder,
            "moveCompany": self._move_company,
            "addEvent": self._add_event,
            "saveEvent": self._save_event,
            "event": self._set_event,
            "moved": self._answer_move,
            "calendar": self._to_calendar,
            "labelMenu": self._show_label_menu,
            "exportCalendar": lambda: export_calendar(self, self._store),
            "track": self._set_track,
            "topic": self._set_topic,
            "showCompanies": self._show_companies,
            "stageMenu": self._show_stage_menu,
            "newAnswer": self._new_answer,
            "openAnswer": self._open_answer,
            "editAnswer": self.answer.edit,
            "saveAnswer": self._save_answer,
            "closeAnswer": self._close_answer,
            "deleteAnswer": self._delete_answer,
            "helpAnswer": self.answer_help.start,
            "agreeHelp": self.answer_help.agree,
            "stopHelp": self.answer_help.stop,
            "closeHelp": self.answer_help.close,
            "keepHelp": self._keep_help,
            "person": self.person.edit,
            "savePerson": self._save_person,
            "register": self._register,
            "finishRegister": self._known(self._finish_registering),
            "dropRegister": self._known(self.accounts.confirm_delete),
            "stage": self._set_stage,
            "rejectStage": self._known(self._reject_stage),
            "update": self._start_update,
            "updateMenu": self._show_update_menu,
            "stopUpdate": self.updater.stop,
            "undo": self._do_undo,
            "web": self._on_web,
            "side": lambda on: self._store.set_setting("shell_side", "1" if on else "0"),
            "chat": self.set_chat,
            "chatWidth": lambda width: self._set_width("chat_width", CHAT_WIDTH, width),
            "sideWidth": lambda width: self._set_width("side_width", SIDE_WIDTH, width),
            "newChat": self.ai.new_chat,
            "openChat": self.ai.open_chat,
            "renameChat": self.ai.rename_chat,
            "deleteChat": self._delete_chat,
            "ask": self._ask,
            "act": self._act,
            "answerAi": self.ai.answer_permit,
            "summarize": lambda visited: self.ai.start(None, visited),
            "stopAi": self.ai.stop,
            "copy": self._copy,
            "setting": self.prefs.set,
            "testAi": self.prefs.test_ai,
            "setupApi": self.prefs.ask_api,
            "openData": self.prefs.open_folder,
            "clearCache": self.prefs.clear_cache,
            "diagnostics": self._set_diagnostics,
            "viewLog": self._view_log,
            "clearLog": self._clear_log,
            "reportBug": self._report_bug,
            "sendReport": self._send_report,
            "setupDone": self._end_setup,
            "saveCopy": self.prefs.ask_copy,
            "restoreCopy": self.prefs.ask_restore,
            "exportAnswers": lambda: export_answers(self, self._store),
        }

    def _on_asked(self, name: str, args: list) -> None:
        if not self._closed:  # vỏ có thể gửi nốt một việc khi cửa sổ vừa đóng
            self._actions[name](*args)

    def _exists(self, account_id: int) -> bool:
        return any(a.id == account_id for a in self._store.accounts())

    def _known(self, slot):
        """Công ty có thể vừa bị xóa, trong khi vỏ còn đang vẽ dòng cũ."""
        return lambda account_id: slot(account_id) if self._exists(account_id) else None

    def _on_ready(self) -> None:
        side = self._store.get_setting("shell_side", "1") == "1"
        self.bridge.push("side", side)
        self.bridge.repeat()
        if question := diagnostics.take_question():
            form = {"consent": "consentForm", "crash": "crashForm"}[question]
            self._open_form(form, {"days": diagnostics.KEEP_DAYS})

    # --- các màn hình ---
    def _leave_web(self) -> None:
        self._opening_timer.stop()
        self.find_bar.close_bar()
        self._current = None
        self._opened = False

    def _turn_to(self, page: str, account_id: int | None) -> None:
        self._margins = None  # chờ vỏ dàn trang mới xong rồi báo lại
        self.slot.hide()
        self._flush()
        self._page, self._shown_id = page, account_id
        self.ai.set_place(
            EVERYONE if page == "dashboard" else account_id,
            self._current if page == "web" else None,
        )

    def _flush(self) -> None:
        """Rời Kho ES, Hồ sơ: lưu phần vừa gõ, và vỏ không cần giữ nội dung hai trang này nữa."""
        self.answer.close()
        self.person.flush()
        for name in ("answers", "person", "personNotes"):
            if self._page == name.removesuffix("Notes"):
                self.bridge.push(name, None)

    def show_dashboard(self) -> None:
        self.show_page("home")

    def show_page(self, name: str) -> None:
        if name not in PAGES:
            return
        if name == self._page:
            self._refresh()
            return
        self._leave_web()
        self._turn_to(name, None)
        self._problem = ""
        if name == "person":
            self.person.load()
            self._push_notes()
        self._push_data()
        self._push_sheet()
        self._push_page()
        if name == "settings":
            self.prefs.load_models()
            self.prefs.weigh()

    def show_company(self, account_id: int) -> None:
        if not self._exists(account_id) or (self._page, self._shown_id) == ("company", account_id):
            return
        self._leave_web()
        self._store.update(account_id, last_viewed=now())
        self._take_news(account_id)
        self._turn_to("company", account_id)
        self._push_data()
        self._push_page()

    def open_account(self, account_id: int) -> None:
        """Mở mypage. Cùng thứ tự với giao diện cũ, chỉ khác chỗ hiện."""
        if not self._exists(account_id):
            return
        if self._current and self._current.account_id == account_id:
            return
        account = self._store.account(account_id)
        self._store.update(account_id, last_viewed=now())
        if not account.url:
            self.show_company(account_id)
            self.say(t("{name} chưa có URL mypage.", name=account.name))
            return
        try:
            session = self._find_or_open(account_id)
        except Exception as error:  # lỗi ở một site không được làm hỏng app
            self._note_not_opened(account_id, error)
            self.show_company(account_id)
            what = type(error).__name__
            self.say(t("Không mở được {name}: {error}", name=account.name, error=what))
            return
        session.show_to_user()
        self.find_bar.close_bar()
        self._opening_timer.stop()
        self._current = session
        self._turn_to("web", account_id)
        self._percent = 0
        self._opened = session.is_ready
        self.stack.setCurrentWidget(session.view)
        if not session.is_ready:
            self._opening_timer.start()
        self._show_news()
        self._push_data()
        self._push_page()
        self._close_spare(session)

    def _reveal_web(self) -> None:
        self._opening_timer.stop()
        if self._current and not self._opened:
            self._opened = True
            self._push_web()
            self._show_slot()

    def _new_session(self, account_id: int, background: bool = False) -> CompanySession:
        session = super()._new_session(account_id, background)
        session.top_page.connect(lambda _page: self._solved.add(account_id))
        session.top_page.connect(lambda _page: self._refresh_soon())
        session.message.connect(lambda _text: self._refresh_soon())
        return session

    def _reopen(self, account_id: int) -> None:
        """Đang ở trang chi tiết thì ở yên đó, chỉ mở lại khi đang xem mypage."""
        self._solved.add(account_id)
        if self._current and self._current.account_id == account_id:
            super()._reopen(account_id)
        else:
            self._close_session(account_id)
            self._refresh()

    def _on_message(self, _text: str) -> None:
        self._push_web()

    def _on_address(self) -> None:
        self._push_web()

    def _on_progress(self, percent: int) -> None:
        self._percent = percent if percent < 100 else 0
        self._push_web()

    def _on_sampled(self, _count: int) -> None:
        self._push_web()

    def _show_news(self) -> None:
        if not self.chat_open:
            return  # để dành tới khi ngăn AI được mở
        account_id = self._current.account_id
        if news := self._take_news(account_id):
            self.ai.show_news(account_id, news)
            self._push_data()

    def _take_news(self, account_id: int) -> list[str]:
        """Lấy tin mới, coi như đã xem, và giữ lại để ngăn AI còn trả lời được tới khi tắt app."""
        news = self._store.take_news(account_id)
        if news:
            self._fresh[account_id] = [*news, *self._fresh.get(account_id, [])]
        return news

    def _on_deleted(self, account_id: int) -> None:
        self._fresh.pop(account_id, None)
        super()._on_deleted(account_id)

    def restore(self, path: Path) -> None:
        for memory in (self._fresh, self._solved, self._kept):
            memory.clear()  # số thứ tự công ty trong bản sao lưu có thể chỉ công ty khác
        self.answer.forget()
        self.answer_help.forget()
        self.person.forget()
        super().restore(path)
        language.choose(QApplication.instance(), self._store.get_setting(language.SETTING))
        self._on_language()

    # --- cập nhật tất cả ---
    def _on_account_updated(self, account_id: int) -> None:
        if (self._page, self._shown_id) == ("company", account_id):
            self._take_news(account_id)  # đang xem đúng công ty này thì coi như đã xem
        self.ai.show_last_summary(account_id)
        self._refresh_soon()

    def _start_update(self, account_id: int, track: str) -> None:
        if self.updater.running or track not in ("", *TRACKS):
            return
        if account_id:
            if not self._exists(account_id):
                return
            # Cảnh báo của các công ty khác từ lượt trước vẫn còn đó
            self._kept |= {o.account_id: o for o in self.updater.outcomes}
            self._kept.pop(account_id, None)
            self._solved.discard(account_id)
        else:
            for memory in (self._kept, self._solved):
                memory.clear()
        self._update_all(track, account_id)
        self._refresh()  # người dùng vừa bấm nút, đáp lại ngay

    def _show_update_menu(self, account_id: int, x: int, y: int) -> None:
        def only(track: str):
            return lambda: self._start_update(account_id, track)

        names = [(t("Chỉ cập nhật {track}", track=t(name)), only(k)) for k, name in TRACKS.items()]
        self._popup(x, y, *names)

    def _show_progress(self) -> None:
        self._refresh_soon()

    def _on_updated(self) -> None:
        if self._closed:
            return
        self._refresh()
        outcomes = self.updater.outcomes
        if self._page == "company" and len(outcomes) == 1:
            self.say(f"{outcomes[0].company}: {translate(outcomes[0].text)}")
        elif self._page != "home" and outcomes:
            self.say(t("Đã cập nhật {n} công ty.", n=len(outcomes)))

    # --- thư mục công ty ---
    def _folder(self, folder_id: int):
        return next((f for f in self._store.folders() if f.id == folder_id), None)

    def _new_folder(self, account_id: int = 0) -> None:
        self._open_form("folderForm", {"id": 0, "tick": account_id})

    def _edit_folder(self, folder_id: int) -> None:
        self._open_form("folderForm", {"id": folder_id, "tick": 0})

    def _open_form(self, name: str, data: dict) -> None:
        self._cover(True)
        self.shell.setFocus()
        self.bridge.send(name, data)

    def _cover(self, on: bool) -> None:
        self._covered = on
        self._show_slot()

    def _save_folder(self, folder_id: int, name: str, ids: list) -> None:
        if not name.strip() or (folder_id and not self._folder(folder_id)):
            return
        members = {i for i in ids if type(i) is int} & {a.id for a in self._store.accounts()}
        self._store.save_folder(folder_id or None, name.strip(), members)
        self._refresh()

    def _open_folder(self, folder_id: int, is_open: bool) -> None:
        self._store.open_folder(folder_id, is_open)
        self._push_data()

    def _show_folder_menu(self, folder_id: int, x: int, y: int) -> None:
        if self._folder(folder_id):
            self._popup(
                x,
                y,
                (t("Đổi tên, chọn công ty..."), lambda: self._edit_folder(folder_id)),
                (t("Bỏ thư mục, giữ các công ty"), lambda: self._drop_folder(folder_id)),
            )

    def _drop_folder(self, folder_id: int) -> None:
        folder = self._folder(folder_id)
        members = {a.id for a in self._store.accounts() if a.folder_id == folder_id}
        self._store.delete_folder(folder_id)
        self._refresh()

        def undo() -> None:
            self._store.save_folder(None, folder.name, members)
            self._refresh()

        self.say(t("Đã bỏ thư mục {name}", name=folder.name), undo)

    def _move_company(self, account_id: int, folder_id: int) -> None:
        folder = self._folder(folder_id)
        if not self._exists(account_id) or (folder_id and folder is None):
            return
        account = self._store.account(account_id)
        if (account.folder_id or 0) == folder_id:
            return
        self._store.update(account_id, folder_id=folder_id or None)
        if folder:
            self._store.open_folder(folder_id, True)  # để thấy công ty vừa chuyển nằm ở đâu
        self._refresh()

        def undo() -> None:
            self._store.update(account_id, folder_id=account.folder_id)
            self._refresh()

        where = folder.name if folder else t("danh sách chung")
        self.say(t("Đã chuyển {name} vào {where}", name=account.name, where=where), undo)

    def _add_folder_menu(self, menu: QMenu, account_id: int) -> None:
        inside = menu.addMenu(theme.icon("folder"), t("Chuyển vào thư mục"))
        now_in = self._store.account(account_id).folder_id
        for folder in self._store.folders():
            action = inside.addAction(folder.name.replace("&", "&&"))
            action.setCheckable(True)
            action.setChecked(folder.id == now_in)
            action.triggered.connect(lambda _=False, i=folder.id: self._move_company(account_id, i))
        if now_in:
            action = inside.addAction(t("Không để trong thư mục nào"))
            action.triggered.connect(lambda _=False: self._move_company(account_id, 0))
        inside.addSeparator()
        inside.addAction(theme.icon("add"), t("Thư mục mới...")).triggered.connect(
            lambda _=False: self._new_folder(account_id)
        )

    # --- thêm sự kiện ---
    def _add_event(self, account_id: int | None = None) -> None:
        accounts = self._store.accounts()
        if not accounts:
            return
        self._open_form(
            "eventForm",
            {
                "account": account_id if self._exists(account_id or 0) else accounts[0].id,
                "kinds": [(key, t(label)) for key, label in EVENT_KINDS.items()],
                "topics": [(key, t(label)) for key, label in TOPICS.items()],
                "tracks": [*((key, t(label)) for key, label in TRACKS.items()), ("", t("Cả hai"))],
            },
        )

    def _save_event(
        self, account_id: int, title: str, kind: str, topic: str, track: str, day: str, time: str
    ) -> None:
        title = " ".join(title.split())
        known = kind in EVENT_KINDS and topic in TOPICS and track in ("", *TRACKS)
        if not (title and known and self._exists(account_id)):
            return
        event = Event(kind, day, time, title, track=track, topic=topic, sorted_by_user=True)
        try:
            when = event.when()
        except ValueError:  # không phải ngày, giờ
            return
        event.day, event.time = when.strftime("%Y-%m-%d"), when.strftime("%H:%M") if time else ""
        if self._store.add_events(account_id, [event]):
            self._refresh()
        else:
            self.say(t("Sự kiện này đã có rồi."))

    # --- dashboard ---
    def _set_view(self, view: View) -> None:
        view.save(self._store)
        self._refresh()

    def _set_track(self, track: str) -> None:
        if track in ("", *TRACKS):
            self._set_view(View(track, View.load(self._store).hidden))

    def _set_topic(self, topic: str) -> None:
        if topic in ("", *TOPICS):
            self._topic = topic
            self._push_sheet()

    def _show_companies(self, ids: list, on: bool) -> None:
        view, known = View.load(self._store), {a.id for a in self._store.accounts()}
        chosen = {i for i in ids if type(i) is int} & known
        hidden = view.hidden - chosen if on else view.hidden | chosen
        self._set_view(View(view.track, frozenset(hidden)))

    def _show_label_menu(self, event_id: int, x: int, y: int) -> None:
        event = next((e for e in self._store.events() if e.id == event_id), None)
        if event is None:
            return

        def choose(track: str, topic: str):
            def slot() -> None:
                self._store.set_event_labels(event_id, track, topic)
                self._refresh()

            return slot

        topics = [(t(v), choose(event.track, k), k == event.topic) for k, v in TOPICS.items()]
        tracks = [*((k, t(v)) for k, v in TRACKS.items()), ("", t("Cả hai khối"))]
        tracks = [(v, choose(k, event.topic), k == event.track) for k, v in tracks]
        self._popup(x, y, *topics, None, *tracks)

    def _show_stage_menu(self, account_id: int, x: int, y: int) -> None:
        if not self._exists(account_id):
            return
        stage, hint = self._store.stages()[account_id], self._store.account(account_id).stage_hint
        items = []
        if hint and hint != stage:
            said = t("Đúng, đang ở {stage}", stage=t(STAGES[hint]))
            items = [
                (said, lambda: self._set_stage(account_id, hint)),
                (t("Không phải"), lambda: self._reject_stage(account_id)),
                None,
            ]
        for key, label in STAGES.items():
            if key or not stage:  # đã vào được mypage thì không còn là chưa rõ
                slot = lambda key=key: self._set_stage(account_id, key)  # noqa: E731
                items.append((t(label), slot, key == stage))
        self._popup(x, y, *items)

    # --- Kho ES, đăng ký mới ---
    def _new_answer(self) -> None:
        self.answer.new()
        self._push_sheet()

    def _open_answer(self, answer_id: int) -> None:
        self.answer.open(answer_id)
        self._push_sheet()

    def _save_answer(self, turn: int) -> None:
        if self.answer.save(turn):
            self.say(t("Đã lưu vào Kho ES"))

    def _close_answer(self) -> None:
        self.answer.close()
        self._push_sheet()

    def _delete_answer(self, answer_id: int) -> None:
        answer = self.answer.delete(answer_id)
        self._push_sheet()
        if answer is None:
            return

        def undo() -> None:
            self._store.put_back_answer(answer)
            self._push_sheet()

        self.say(t("Đã xóa câu trả lời: {topic}", topic=answer.topic), undo)

    def _keep_help(self, turn: int) -> None:
        answer_id = self.answer_help.keep(turn)
        if answer_id is None:
            return
        self._push_sheet()

        def undo() -> None:
            self.answer.delete(answer_id)
            self._push_sheet()

        self.say(t("Đã lưu bản của AI thành một câu mới"), undo)

    def _save_person(self) -> None:
        if self._page == "person":  # trang khác thì hồ sơ có thể chưa được đọc lên
            self.person.save()
            self.say(t("Đã lưu hồ sơ"))

    def _register(self, name: str, url: str) -> None:
        name, url = name.strip(), url.strip()
        self._problem = pages.register_problem(self._store, name, url)
        if self._problem:
            self._push_sheet()
        else:
            self._start_registering(name, url)

    # --- sự kiện và bước tuyển chọn ---
    def _set_event(self, event_id: int, status: str) -> None:
        event = next((e for e in self._store.events() if e.id == event_id), None)
        if event is None or status not in STATUS_SAID:
            return
        self._store.set_event_status(event_id, status)
        self._refresh()

        def undo() -> None:
            self._store.set_event_status(event_id, event.status)
            self._refresh()

        self.say(f"{t(STATUS_SAID[status])}: {event.title}", undo)

    def _answer_move(self, event_id: int, moved: bool) -> None:
        self._store.answer_move(event_id, moved)
        self._refresh()

    def _to_calendar(self, event_id: int) -> None:
        if event := next((e for e in self._store.events() if e.id == event_id), None):
            open_google_calendar(self, event, self._store.account(event.account_id).name)

    def _set_stage(self, account_id: int, stage: str) -> None:
        if not self._exists(account_id) or stage not in STAGES:
            return
        before = self._store.account(account_id)
        self._store.set_stage(account_id, stage)
        self._refresh()

        def undo() -> None:
            self._store.update(
                account_id,
                stage=before.stage,
                stage_hint=before.stage_hint,
                stage_rejected=before.stage_rejected,
            )
            self._refresh()

        self.say(f"{before.name}: {t(STAGES[stage])}", undo)

    def _reject_stage(self, account_id: int) -> None:
        self._store.reject_stage_hint(account_id)
        self._refresh()

    def _do_undo(self) -> None:
        undo, self._undo = self._undo, None
        if undo:
            undo()

    # --- trang web và AI ---
    def _show_menu(self, account_id: int, x: int, y: int) -> None:
        if self._exists(account_id):
            position = self.shell.mapToGlobal(QPoint(x, y))
            self.accounts.show_menu(
                account_id, position, lambda menu: self._add_folder_menu(menu, account_id)
            )

    def _close_web(self) -> None:
        """Tắt hẳn trang đang mở. Cookie vẫn còn trong hồ sơ, lần sau mở lại như bình thường."""
        account_id = self._current.account_id
        if self._current.registering:
            answer = QMessageBox.question(
                self,
                t("Tắt mypage"),
                t("Bạn đang đăng ký ở trang này. Tắt đi thì những gì đã điền sẽ mất. Vẫn tắt?"),
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.show_company(account_id)
        self._close_session(account_id)
        self._refresh()  # lời nhắn của trang vừa tắt không còn đúng nữa

    def _on_web(self, what: str, x: int, y: int) -> None:
        session = self._current
        if session is None:
            return
        view = session.view
        if what == "login":
            self._popup(
                x,
                y,
                (t("Điền ID và mật khẩu, tôi tự bấm"), session.fill_only),
                (t("Cho app thử đăng nhập lại"), self._retry_login),
            )
        elif what == "form":
            self._popup(
                x,
                y,
                (t("Điền hồ sơ vào trang này"), session.fill_person),
                (t("Mở link đăng ký trong email..."), lambda: ask_link(self, session)),
                (t("Lưu mẫu form này"), session.save_form),
            )
        elif what == "more":
            fit = self._store.get_setting("fit_width", "1") == "1"
            self._popup(
                x,
                y,
                (t("Tìm trong trang") + "\tCtrl+F", lambda: self.find_bar.open_for(view)),
                (
                    t("Để trang ở cỡ gốc") if fit else t("Thu nhỏ trang cho vừa bề ngang"),
                    lambda: self._set_fit(not fit),
                ),
                (
                    t("Mở bằng trình duyệt ngoài"),
                    lambda: QDesktopServices.openUrl(view.url()),
                ),
                (
                    t("Sửa, xóa, yêu thích công ty này..."),
                    lambda: self._show_menu(session.account_id, x, y),
                ),
            )
        elif what in (
            slots := {
                "back": view.back,
                "forward": view.forward,
                "reload": view.reload,
                "home": session.go_home,
                "find": lambda: self.find_bar.open_for(view),
                "skip": self._reveal_web,
                "close": self._close_web,
                "fill": session.fill_person,
                "sample": session.save_form,
                "link": lambda: ask_link(self, session),
                "finish": lambda: self._finish_registering(session.account_id),
            }
        ):
            slots[what]()

    def _popup(self, x: int, y: int, *items: tuple | None) -> None:
        """Mỗi mục là (chữ, việc) hoặc (chữ, việc, đang chọn). None là vạch ngăn."""
        menu = QMenu(self)
        for item in items:
            if item is None:
                menu.addSeparator()
                continue
            text, slot, *checked = item
            action = menu.addAction(text)
            action.triggered.connect(lambda _=False, slot=slot: slot())
            if checked:
                action.setCheckable(True)
                action.setChecked(checked[0])
        menu.exec(self.shell.mapToGlobal(QPoint(x, y)))

    def set_chat(self, on: bool) -> None:
        self.chat_open = on
        self._store.set_setting("ai_open", "1" if on else "0")
        self._push_panel()
        if on and self._current:
            self._show_news()

    def _toggle_chat(self) -> None:
        if self.ai.shown_id() is not None:
            self.set_chat(not self.chat_open)

    def _ask(self, question: str, include_visited: bool) -> None:
        if question := question.strip():
            self.ai.start(question, include_visited)

    def _act(self, task: str) -> None:
        """AI làm trên mypage. Đang ở trang chi tiết thì mở mypage lên trước."""
        account_id = self.ai.shown_id()
        if not (task := task.strip()) or account_id in (None, EVERYONE) or self.ai.busy():
            return
        if self._current is None:
            self.open_account(account_id)
        self.ai.act(task)

    def _show_permit(self) -> None:
        if not self.chat_open:
            self.set_chat(True)

    def _open_for_update(self, account_id: int) -> tuple[CompanySession | None, str]:
        if self.ai.acting_on(account_id):
            return None, t("AI đang làm trên trang công ty này nên app không động vào.")
        return super()._open_for_update(account_id)

    def _end_setup(self) -> None:
        self._store.set_setting(setup.SETTING, "done")
        self._refresh()

    def _set_width(self, name: str, limits: tuple[int, int, int], width: int) -> None:
        least, _usual, most = limits
        self._store.set_setting(name, str(max(least, min(width, most))))
        self._push_panel()

    def _delete_chat(self, chat_id: int) -> None:
        if chat := self.ai.delete_chat(chat_id):
            self.say(t("Đã xóa phiên: {title}", title=chat.title), lambda: self.ai.put_back(chat))

    def _copy(self, text: str) -> None:
        QGuiApplication.clipboard().setText(text)
        self.say(t("Đã chép"))

    # --- phím, lỗi, đóng ---
    def _add_shortcuts(self) -> None:
        def web(what: str):
            return lambda: self._on_web(what, 0, 0)

        def shell(what: str):
            def ask() -> None:
                self.shell.setFocus()
                self.bridge.send("key", what)

            return ask

        for keys, slot in (
            ("Ctrl+K", shell("search")),
            ("Ctrl+B", shell("side")),
            ("Ctrl+1", self.show_dashboard),
            ("Ctrl+2", lambda: self.show_page("dashboard")),
            ("Ctrl+3", lambda: self.show_page("answers")),
            ("Ctrl+4", lambda: self.show_page("person")),
            ("Ctrl+5", lambda: self.show_page("register")),
            ("Ctrl+,", lambda: self.show_page("settings")),
            ("Ctrl+J", self._toggle_chat),
            ("Ctrl+F", web("find")),
            ("F5", web("reload")),
            ("Ctrl+R", web("reload")),
            ("Alt+Left", web("back")),
            ("Alt+Right", web("forward")),
        ):
            QShortcut(QKeySequence(keys), self).activated.connect(slot)

    def _show_crash(self, what: str) -> None:
        can_report = diagnostics.is_on()
        self._undo = self._report_bug if can_report else None
        text = t(
            "Có lỗi trong app ({error}). App vẫn chạy tiếp, nhưng việc vừa làm có thể chưa xong.",
            error=translate(what),
        )
        self.bridge.send(
            "toast", {"text": text, "undo": can_report, "label": t("Báo lỗi"), "stay": True}
        )

    # --- chẩn đoán ---
    def _set_diagnostics(self, on: bool) -> None:
        diagnostics.turn(on)
        self._refresh()

    def _view_log(self) -> None:
        self._open_form("logForm", {"text": diagnostics.raw_text()})

    def _clear_log(self) -> None:
        diagnostics.clear()
        self.say(t("Đã xóa log."))

    def _report_bug(self) -> None:
        title, body = report.build()
        self._open_form("reportForm", {"title": title, "body": body, "most": report.MAX_TITLE})

    def _send_report(self, title: str, body: str) -> None:
        """Người dùng vừa duyệt bản xem trước. App chỉ mở trình duyệt, việc gửi là của họ."""
        url, cut = report.issue_url(title, body)
        opened = open_issue(url)
        if opened and not cut:
            return
        QGuiApplication.clipboard().setText(body)
        text = (
            t("Bản báo lỗi quá dài nên app đã bớt. Bản đầy đủ nằm trong clipboard, có thể dán vào.")
            if opened
            else t("Không mở được trình duyệt. Bản báo lỗi đã chép vào clipboard.")
        )
        self.bridge.send("toast", {"text": text, "undo": False, "stay": True})

    def closeEvent(self, event) -> None:
        if self._closed:
            return
        geometry = bytes(self.saveGeometry().toBase64()).decode("ascii")
        self._store.set_setting("window_geometry", geometry)
        self.answer.close()
        self.person.flush()
        self._closed = True  # từ đây dữ liệu có thể đóng bất cứ lúc nào
        theme.notifier.changed.disconnect(self._on_look)
        self.updater.shutdown()
        self.answer_help.forget()
        self.ai.shutdown()
        self.prefs.shutdown()
        self._close_all()
        self.shell.shut()
        super().closeEvent(event)
