"""Ngăn AI của vỏ mới: mỗi công ty có nhiều phiên chat, lưu trong SQLite. Không vẽ gì.

Hỏi được ở ba chỗ. Trên mypage thì AI đọc trang đang mở. Ở trang chi tiết công ty thì AI đọc những
gì app đã lưu: ngày, tin mới, các bản tóm tắt. Ở Dashboard cũng vậy, nhưng của mọi công ty
(EVERYONE). Tất cả đều qua cùng một bộ lọc ID, mật khẩu, thông tin cá nhân. Câu hỏi được lọc
trước khi lưu, nên thứ bí mật không vào được SQLite.

Trên mypage, người dùng còn ra lệnh được cho AI bấm, điền trên trang. Phần đó ở
page_agent.py, ở đây chỉ ghi từng việc vào phiên chat.
"""

from collections.abc import Callable
from datetime import date, timedelta

from PySide6.QtCore import QObject, Signal

from ..ai import Page
from ..autologin import MAX_FAILS
from ..digest import answer_text, text_of
from ..i18n import t, translate
from ..labels import TRACKS
from ..redact import redact
from ..store import EVENT_KINDS, EVERYONE, STAGES, Account, Chat, Event, Store
from .ai_chat import HISTORY, AIChat, Message
from .ai_job import everyones_hidden_words, hidden_words, summary_mark
from .browser import CompanySession
from .page_agent import PageAgent, Permit
from .snapshot import only_host

TITLE = 60
SUMMARIES = 3  # số bản tóm tắt gửi kèm khi hỏi ở trang chi tiết
PAST_DAYS = 30  # hỏi về mọi công ty thì bỏ việc đã qua lâu hơn thế
EVERY_COMPANY = "tất cả công ty tôi đang theo dõi"  # tên ghi trong câu gửi AI


class ChatSessions(AIChat):
    permit_wanted = Signal()  # AI đang chờ người dùng cho phép một việc

    def __init__(
        self,
        store: Store,
        parent: QObject | None = None,
        session_of: Callable[[int], CompanySession | None] = lambda _id: None,
        news_of: Callable[[int], list[str]] = lambda _id: [],
    ):
        super().__init__(store, parent)
        self._session_of, self._news_of = session_of, news_of
        self._account_id: int | None = None
        self._open: dict[int, int | None] = {}  # công ty -> phiên đang mở, None là phiên mới tinh
        self._agent: PageAgent | None = None
        self._agent_chat = 0

    # --- đang ở đâu ---
    def set_place(self, account_id: int | None, session: CompanySession | None = None) -> None:
        """session: trang mypage đang hiện. Không có tức là đang ở trang chi tiết."""
        if self._agent and self._agent.session is not session:
            self._agent.stop(t("Bạn rời trang nên AI dừng."))
        self._account_id, self._session = account_id, session
        if account_id is not None and account_id not in self._open:
            chats = self._store.chats(account_id)
            self._load(account_id, chats[0].id if chats else None)
        self.changed.emit()

    def shown_id(self) -> int | None:
        return self._account_id

    def _is_there(self, account_id: int) -> bool:
        return account_id == EVERYONE or any(a.id == account_id for a in self._store.accounts())

    def chat_id(self) -> int | None:
        return self._open.get(self._account_id)

    def busy(self) -> bool:
        return self._job is not None or self._agent is not None

    def running_chat(self) -> int | None:
        if self._agent:
            return self._agent_chat
        return self._request.chat_id if self._job is not None else None

    def has_open_pages(self) -> bool:
        """Đang ở trang chi tiết, nhưng mypage của công ty này vẫn mở sẵn phía sau."""
        if self._account_id is None or self._session is not None:
            return False
        session = self._session_of(self._account_id)
        return session is not None and session.is_ready

    def hint(self) -> str:
        if self.permit():
            return ""
        if self._agent and self.running_chat() == self.chat_id():
            return t("AI đang làm trên trang, mỗi bước thường mất 10-30 giây...")
        if self.busy():
            if self.running_chat() == self.chat_id():
                return t("AI đang đọc, thường mất 10-30 giây...")
            return t("AI đang trả lời ở phiên khác. Xong thì bạn hỏi tiếp được.")
        if self._account_id is None or self.messages():
            return ""
        if self._session:
            return t("Tóm tắt trang này, hoặc hỏi bất cứ điều gì về nó.")
        if self._account_id == EVERYONE:
            return t("Hỏi về mọi công ty cùng lúc. AI đọc các ngày và bản tóm tắt app đã lưu.")
        return t("Hỏi về công ty này. AI đọc các ngày, tin mới và bản tóm tắt app đã lưu.")

    # --- các phiên ---
    def chats(self) -> list[Chat]:
        return self._store.chats(self._account_id) if self._account_id is not None else []

    def _load(self, account_id: int, chat_id: int | None) -> None:
        chat = self._store.chat(chat_id) if chat_id is not None else None
        self._open[account_id] = chat.id if chat else None
        self._chats[account_id] = [Message(*m) for m in chat.messages] if chat else []

    def new_chat(self) -> None:
        if self._account_id is not None:
            self._load(self._account_id, None)
            self.changed.emit()

    def open_chat(self, chat_id: int) -> None:
        if any(chat.id == chat_id for chat in self.chats()):
            self._load(self._account_id, chat_id)
            self.changed.emit()

    def rename_chat(self, chat_id: int, title: str) -> None:
        if title := " ".join(title.split())[:TITLE]:
            self._store.rename_chat(chat_id, title)
            self.changed.emit()

    def delete_chat(self, chat_id: int) -> Chat | None:
        """Trả về phiên vừa xóa để hoàn tác."""
        chat = self._store.chat(chat_id)
        if chat is None:
            return None
        if self.running_chat() == chat_id:
            self.stop()
        self._store.delete_chat(chat_id)
        if self._open.get(chat.account_id) == chat_id:
            self._load(chat.account_id, None)
        self.changed.emit()
        return chat

    def put_back(self, chat: Chat) -> None:
        if self._is_there(chat.account_id):
            self._store.put_back_chat(chat)
            self.changed.emit()

    def forget(self, account_id: int) -> None:
        super().forget(account_id)
        self._open.pop(account_id, None)

    def forget_all(self) -> None:
        super().forget_all()
        self._open.clear()

    def show_last_summary(self, account_id: int) -> None:
        """Bản tóm tắt từ Cập nhật tất cả: trang chi tiết đã hiện nó, nên chỉ nhắc khi ở mypage."""
        if self._session and self._session.account_id == account_id:
            super().show_last_summary(account_id)

    def _keep(self, account_id: int, chat_id: int, message: Message) -> None:
        if self._store.chat(chat_id) is None:
            return  # phiên đã bị xóa trong lúc chờ AI
        self._store.add_chat_message(chat_id, message.role, message.text, message.caption)
        if self._open.get(account_id) == chat_id:
            self._chats[account_id].append(message)

    # --- hỏi AI ---
    def start(self, question: str | None, include_visited: bool) -> None:
        session, account_id = self._session, self._account_id
        if account_id is None or self.busy() or (question is None and session is None):
            return
        account, secrets = self._about(account_id)
        if secrets is None:
            return
        history = self._history()
        if question is None:
            asked = t("Tóm tắt trang này")
            title = t("Tóm tắt {title}", title=only_host(session.view.title()))
        else:
            asked = title = redact(question, secrets)
        chat_id = self._write_down(account_id, asked, redact(title, secrets))
        self.changed.emit()

        def ask(pages: list[Page]) -> None:
            self._ask_about(account, chat_id, pages, question, history, secrets, session)

        if account_id == EVERYONE:
            ask(stored_pages(self._store, self._news_of))
            return
        saved = [stored_page(self._store, account, self._news_of(account_id))]
        if session:
            session.read_pages(include_visited, lambda p: ask(p if question is None else p + saved))
        elif include_visited and self.has_open_pages():
            self._session_of(account_id).read_pages(True, lambda pages: ask(saved + pages))
        else:
            ask(saved)

    def _about(self, account_id: int) -> tuple[Account, list[str] | None]:
        """Công ty, và những chuỗi phải lọc. Không đọc được mật khẩu thì báo, và không gửi gì."""
        if account_id == EVERYONE:
            account = Account(EVERYONE, EVERY_COMPANY, "", "")
            secrets = everyones_hidden_words(self._store)
        else:
            account = self._store.account(account_id)
            secrets = hidden_words(self._store, account)
        if secrets is None:
            text = t("Không đọc được Credential Manager nên app không gửi cho AI.")
            self._say(account_id, Message("note", text))
        return account, secrets

    def _write_down(self, account_id: int, asked: str, title: str) -> int:
        """Ghi câu của người dùng vào phiên đang mở, chưa có thì tạo phiên."""
        chat_id = self.chat_id()
        if chat_id is None:
            chat_id = self._store.add_chat(account_id, " ".join(title.split())[:TITLE])
            self._open[account_id] = chat_id
        self._keep(account_id, chat_id, Message("user", asked))
        return chat_id

    # --- AI làm trên trang ---
    def act(self, task: str) -> None:
        """Chỉ khi mypage đang hiện: người dùng phải nhìn thấy AI làm gì."""
        session = self._session
        if session is None or self.busy():
            return
        if session.unattended():
            text = t("App đang tự đọc công ty này. Chờ cập nhật xong rồi bảo AI làm.")
            self._say(session.account_id, Message("note", text))
            return
        account, secrets = self._about(session.account_id)
        if secrets is None:
            return
        history = self._history()
        asked = redact(task, secrets)
        chat_id = self._agent_chat = self._write_down(account.id, asked, asked)

        def keep(role: str, text: str) -> None:
            self._keep(account.id, chat_id, Message(role, redact(text, secrets)))
            self.changed.emit()

        def finish(role: str, text: str) -> None:
            self._agent = None
            keep(role, text)

        self._agent = PageAgent(self._store, session, account, asked, history, secrets, self)
        self._agent.stepped.connect(lambda text: keep("step", text))
        self._agent.changed.connect(self._on_agent_changed)
        self._agent.finished.connect(finish)
        self._agent.start()
        self.changed.emit()

    def _on_agent_changed(self) -> None:
        self.changed.emit()
        if self.permit():
            self.permit_wanted.emit()

    def permit(self) -> Permit | None:
        """Việc AI đang xin phép, nếu phiên đang mở là phiên của nó."""
        mine = self._agent and self.running_chat() == self.chat_id()
        return self._agent.permit if mine else None

    def answer_permit(self, permit_id: int, yes: bool) -> None:
        if self.permit():
            self._agent.answer(permit_id, yes)

    def acting_on(self, account_id: int) -> bool:
        return self._agent is not None and self._agent.session.account_id == account_id

    def stop(self) -> None:
        if self._agent:
            self._agent.stop()
        super().stop()

    def _history(self) -> list[tuple[str, str]]:
        talk = [m for m in self.messages() if m.role in ("user", "ai")][-HISTORY:]
        return [("Tôi" if m.role == "user" else "AI", m.text) for m in talk]

    def _ask_about(self, account, chat_id, pages, question, history, secrets, session) -> None:
        if self._job is not None:
            return
        if not pages[0].text.strip():
            self._say(account.id, Message("note", t("Trang này không có chữ để đọc.")))
            return
        at_top = question is None and session.at_top()
        mark = summary_mark(pages[0].text) if at_top else ""
        self._launch(account, pages, question, history, secrets, mark, chat_id)

    def _on_done(self, _account_id: int, text: str) -> None:
        request = self._request
        self._job = self._runner = None
        if not self._is_there(request.account_id):
            self.changed.emit()
            return
        saved, note = True, ""
        if request.question is not None:
            text = answer_text(text, request.pages)
        else:
            saved, note = self._save_summary(request, text)
        if saved and request.question is None:
            text = text_of(self._store.summaries(request.account_id)[0], self._track())
        if saved:
            self._keep(request.account_id, request.chat_id, Message("ai", text))
        if note:
            self._say(request.account_id, Message("note", note))
        self.changed.emit()
        if request.question is None:
            self.updated.emit()

    def _on_failed(self, account_id: int, text: str) -> None:
        super()._on_failed(account_id, translate(text))


def stored_page(store: Store, account: Account, news: list[str]) -> Page:
    """Những gì app đã biết về một công ty, viết thành một trang cho AI đọc.

    Không có login ID và URL. Phần chữ còn lại vẫn đi qua bộ lọc của prompt.py.
    """
    parts = [f"Bước tuyển chọn đang ghi trong app: {STAGES[store.stages()[account.id]]}"]
    for name, text in (("文系", account.status_bun), ("理系", account.status_ri)):
        if text:
            parts.append(f"Công ty đang nhận gì ({name}): {text}")
    if account.note:
        parts.append(f"Ghi chú của tôi: {account.note}")
    events = [e for e in store.events(account.id) if e.status != "hidden"]
    lines = [
        f"- {e.day} {e.time or '(không rõ giờ)'}, {EVENT_KINDS[e.kind]}: {e.title}"
        f" ({e.original}), {'đã xong' if e.status == 'done' else 'chưa xong'}"
        for e in events
    ]
    parts.append("Các ngày đã ghi:\n" + ("\n".join(lines) or "(chưa có)"))
    if news:
        parts.append("Dòng mới trên mypage:\n" + "\n".join(f"- {line}" for line in news))
    newest = {}
    for summary in store.summaries(account.id):
        newest.setdefault(summary.page_title, summary)
    for summary in list(newest.values())[:SUMMARIES]:
        title = only_host(summary.page_title)
        parts.append(
            f"Bản tóm tắt ngày {summary.created_at}, trang {title}:\n{text_of(summary, plain=True)}"
        )
    return Page("Dữ liệu app đã lưu về công ty này", "", "\n\n".join(parts), "app")


def stored_pages(store: Store, news_of: Callable[[int], list[str]]) -> list[Page]:
    """Mọi công ty: một trang tổng quan, rồi mỗi công ty một trang chi tiết ngắn.

    Tổng quan đứng đầu, để AI đọc trước. Không có login ID và URL.
    Tin chưa đọc được gửi kèm nhưng vẫn còn là chưa đọc.
    """
    stages, unread = store.stages(), store.unread_news()
    folders = {folder.id: folder.name for folder in store.folders()}
    names, lines, details = {}, [], []
    for account in store.accounts():
        names[account.id] = account.name
        about = [f"bước: {STAGES[stages[account.id]]}"]
        if account.registering:
            about.append("đang đăng ký, chưa có tài khoản")
        if account.login_fails >= MAX_FAILS:
            about.append("đăng nhập thất bại, tôi phải tự xem lại")
        if account.favorite:
            about.append("yêu thích")
        if account.folder_id in folders:
            about.append(f"thư mục {folders[account.folder_id]}")
        for name, text in (("文系", account.status_bun), ("理系", account.status_ri)):
            if text:
                about.append(f"đang nhận gì ({name}): {text}")
        if account.note:
            about.append(f"ghi chú của tôi: {account.note}")
        lines.append(f"- {account.name}: {'; '.join(about)}")

        parts = []
        if news := [*unread.get(account.id, []), *news_of(account.id)]:
            parts.append("Dòng mới trên mypage:\n" + "\n".join(f"- {line}" for line in news))
        if summaries := store.summaries(account.id):
            text = text_of(summaries[0], plain=True)
            parts.append(f"Bản tóm tắt ngày {summaries[0].created_at}:\n{text}")
        if parts:
            details.append(Page(account.name, "", "\n\n".join(parts), "app"))

    oldest = f"{date.today() - timedelta(days=PAST_DAYS):%Y-%m-%d}"
    events = [e for e in store.events() if e.status != "hidden" and e.day >= oldest]
    events.sort(key=Event.when)
    days = [
        f"- {e.day} {e.time or '(không rõ giờ)'}, {names[e.account_id]}, {EVENT_KINDS[e.kind]}: "
        f"{e.title} ({e.original}){f', khối {TRACKS[e.track]}' if e.track else ''}, "
        f"{'đã xong' if e.status == 'done' else 'chưa xong'}"
        for e in events
    ]
    text = "Các công ty:\n" + ("\n".join(lines) or "(chưa có)")
    text += "\n\nCác ngày đã ghi, theo thứ tự thời gian:\n" + ("\n".join(days) or "(chưa có)")
    return [Page("Tổng quan mọi công ty app đã lưu", "", text, "app"), *details]
