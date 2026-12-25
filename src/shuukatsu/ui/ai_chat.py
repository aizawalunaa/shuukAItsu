"""Chat với AI về trang đang mở: tóm tắt, hỏi, xem lại bản cũ. Không vẽ gì.

Ngăn AI kiểu Qt (ai_panel.py) và vỏ HTML cùng dùng lớp này, nên việc lọc ID, mật khẩu trước khi gửi
chỉ có một chỗ.
"""

from dataclasses import dataclass, replace

from PySide6.QtCore import QObject, QThreadPool, Signal

from ..ai import Page, Runner
from ..diagnostics import System
from ..digest import answer_text, read_answer, read_summary, text_of
from ..i18n import t
from ..prompt import build_question, build_summary
from ..store import Account, Store, Summary
from ..view import View
from .ai_job import (
    Job,
    already_told,
    chosen_provider,
    hidden_words,
    make_runner,
    save_summary,
    summary_mark,
)
from .browser import CompanySession

NEWS_LINES = 12
HISTORY = 6  # số tin nhắn gần nhất gửi kèm để AI hiểu câu hỏi nối tiếp
SUGGESTIONS = {  # chữ trên nút: câu gửi cho AI
    "Hạn gần nhất?": "Hạn chót nào gần nhất?",
    "Chuẩn bị gì?": "Tôi cần chuẩn bị gì cho việc sắp tới?",
}


@dataclass
class Message:
    role: str  # user, ai, news (dòng mới trên trang), note
    text: str
    caption: str = ""


@dataclass
class _Request:
    account_id: int
    company: str
    title: str
    label: str
    question: str | None
    mark: str  # dấu nội dung nếu là trang đầu mypage
    pages: dict[str, str]  # chữ đã gửi, để kiểm câu gốc
    chat_id: int | None = None  # phiên chat, chỉ vỏ mới có


class AIChat(QObject):
    changed = Signal()  # có tin nhắn mới, hoặc AI vừa bắt đầu, vừa xong
    updated = Signal()  # có bản tóm tắt hoặc sự kiện mới

    def __init__(self, store: Store, parent: QObject | None = None):
        super().__init__(parent)
        self._store = store
        self._session: CompanySession | None = None
        self._chats: dict[int, list[Message]] = {}
        self._job: Job | None = None
        self._runner: Runner | None = None
        self._request: _Request | None = None

    @property
    def session(self) -> CompanySession | None:
        return self._session

    def set_session(self, session: CompanySession | None) -> None:
        self._session = session
        if session and session.account_id not in self._chats:
            saved = self._store.summaries(session.account_id)
            self._chats[session.account_id] = [self._as_message(saved[0])] if saved else []
        self.changed.emit()

    def forget(self, account_id: int) -> None:
        self._chats.pop(account_id, None)

    def forget_all(self) -> None:
        self._chats.clear()

    def busy(self) -> bool:
        return self._job is not None

    def show_last_summary(self, account_id: int) -> None:
        """Chat chưa mở lần nào thì thôi: lúc mở sẽ tự lấy bản mới nhất."""
        if account_id in self._chats:
            self._say(account_id, self._as_message(self._store.summaries(account_id)[0]))

    def show_news(self, account_id: int, lines: list[str]) -> None:
        text = "\n".join(f"・{line}" for line in lines[:NEWS_LINES])
        if len(lines) > NEWS_LINES:
            text += "\n" + t("và {n} dòng nữa", n=len(lines) - NEWS_LINES)
        self._say(account_id, Message("news", text, t("Mới so với lần xem trước")))

    def transcript(self) -> str:
        return "\n".join(m.text for m in self.messages())

    def messages(self) -> list[Message]:
        return self._chats.get(self.shown_id(), [])

    def shown_id(self) -> int | None:
        return self._session.account_id if self._session else None

    def hint(self) -> str:
        """Câu ở cuối khung chat: nên làm gì, hoặc đang chờ gì."""
        if self._job is not None:
            mine = self._session and self._session.account_id == self._request.account_id
            what = "Đang đọc trang" if mine else f"Đang trả lời cho {self._request.company}"
            return f"{what}, thường mất 10-30 giây..."
        if not self._session:
            return "Mở một công ty để tóm tắt trang hoặc hỏi AI về trang đó."
        if not self.messages():
            return "Bấm Tóm tắt, hoặc hỏi bất cứ điều gì về trang đang mở."
        return ""

    def _say(self, account_id: int, message: Message) -> None:
        self._chats.setdefault(account_id, []).append(message)
        if self.shown_id() == account_id:
            self.changed.emit()

    def history(self) -> list[Summary]:
        return self._store.summaries(self._session.account_id)[:20] if self._session else []

    def show_summary(self, account_id: int, summary: Summary) -> None:
        self._say(account_id, self._as_message(summary))

    # --- hỏi AI ---
    def start(self, question: str | None, include_visited: bool) -> None:
        """question trống là tóm tắt trang."""
        if self._session is None or self._job is not None:
            return
        session = self._session
        session.read_pages(include_visited, lambda pages: self._send(session, pages, question))

    def stop(self) -> None:
        if self._runner:
            self._runner.cancel()

    def _send(self, session: CompanySession, pages: list[Page], question: str | None) -> None:
        if self._job is not None or session is not self._session:
            return
        account = self._store.account(session.account_id)
        history = [
            ("Tôi" if m.role == "user" else "AI", m.text)
            for m in self.messages()
            if m.role in ("user", "ai")
        ][-HISTORY:]
        if question:
            self._say(account.id, Message("user", question))
        if not pages[0].text.strip():
            self._say(account.id, Message("note", "Trang này không có chữ để đọc."))
            return
        secrets = hidden_words(self._store, account)
        if secrets is None:
            text = "Không đọc được Credential Manager nên app không gửi cho AI."
            self._say(account.id, Message("note", text))
            return
        mark = summary_mark(pages[0].text) if session.at_top() else ""
        self._launch(account, pages, question, history, secrets, mark)

    def _track(self) -> str:
        return View.load(self._store).track

    def _launch(
        self,
        account: Account,
        pages: list[Page],
        question: str | None,
        history: list[tuple[str, str]],
        secrets: list[str],
        mark: str,
        chat_id: int | None = None,
    ) -> None:
        """Mọi thứ gửi cho AI đi qua đây, và qua bộ lọc của prompt.py."""
        if mark:
            pages = [replace(pages[0], kind="trang_dau"), *pages[1:]]
        if question is None:
            known = already_told(self._store, account.id)
            prompt = build_summary(account.name, pages, secrets, known)
        else:
            prompt = build_question(account.name, pages, question, secrets, history)
        provider = chosen_provider(self._store)
        title = pages[0].title or t("(không tên)")
        self._request = _Request(
            account.id, account.name, title, provider.label, question, mark, prompt.pages, chat_id
        )
        self._runner = make_runner(self._store)
        self._job = Job(
            account.id,
            provider,
            prompt,
            self._runner,
            read_summary if question is None else read_answer,
            System.of(account.url) if question is None else None,
        )
        # Nối vào phương thức của QObject này để Qt chuyển kết quả về luồng giao diện
        self._job.signals.done.connect(self._on_done)
        self._job.signals.failed.connect(self._on_failed)
        self.changed.emit()
        QThreadPool.globalInstance().start(self._job)

    def _on_done(self, _account_id: int, text: str) -> None:
        request = self._request
        self._job = self._runner = None
        if not any(a.id == request.account_id for a in self._store.accounts()):
            self.changed.emit()  # công ty đã bị xóa trong lúc chờ
            return
        if request.question is not None:
            self._say(request.account_id, Message("ai", answer_text(text, request.pages)))
            self.changed.emit()
            return
        saved, note = self._save_summary(request, text)
        if saved:
            self.show_last_summary(request.account_id)
        if note:
            self._say(request.account_id, Message("note", note))
        self.changed.emit()
        self.updated.emit()

    def _save_summary(self, request: _Request, text: str) -> tuple[bool, str]:
        """Lưu bản tóm tắt và các ngày trong đó. Trả về (đã lưu, câu báo cho người dùng)."""
        added = save_summary(
            self._store,
            request.account_id,
            request.title,
            request.label,
            text,
            request.pages,
            request.mark,
        )
        if added is None:
            return False, t(
                "AI không trả về danh sách ngày, nên dashboard chưa được cập nhật từ trang này."
            )
        view = View.load(self._store)
        away = sum(not view.in_track(event) for event in added)
        note = t("Đã thêm {n} sự kiện vào dashboard.", n=len(added)) if added else ""
        if away:
            note += " " + t("{n} sự kiện đang ẩn vì thuộc khối khác.", n=away)
        return True, note

    def _on_failed(self, _account_id: int, text: str) -> None:
        self._job = self._runner = None
        self._say(self._request.account_id, Message("note", text))
        self.changed.emit()

    def shutdown(self) -> None:
        self.stop()
        QThreadPool.globalInstance().waitForDone(5000)

    def _as_message(self, summary: Summary) -> Message:
        caption = f"Tóm tắt {summary.created_at}, {summary.page_title}"
        return Message("ai", text_of(summary, self._track()), caption)
