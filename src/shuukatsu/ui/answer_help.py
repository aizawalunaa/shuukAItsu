"""AI giúp viết ES ở Kho ES: góp ý, rút cho vừa số chữ, soạn nháp. Không vẽ gì.

Chỉ chạy khi người dùng bấm, và không bao giờ tự sửa bài: kết quả nằm bên dưới, vỏ đưa vào bài khi
người dùng bấm. Kết quả chỉ giữ trong bộ nhớ, tới khi đóng hoặc tắt app.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass, field, replace

from PySide6.QtCore import QObject, QThreadPool, Signal

from .. import es
from ..i18n import t, translate
from ..prompt import build_es
from ..store import Answer, Store
from .ai_job import Job, chosen_provider, everyones_hidden_words, make_runner
from .answers import COMMON
from .chat_sessions import stored_page
from .drafts import AnswerDraft

AGREED = "es_ai"  # tên AI mà người dùng đã đồng ý gửi nội dung ES tới


def _key(turn: int, answer: Answer) -> int:
    """Câu chưa lưu thì chưa có số, nên dùng lượt mở."""
    return answer.id or -turn


@dataclass
class _Request:
    """Một lần nhờ AI, giữ nguyên bài lúc bấm: người dùng có thể gõ tiếp trong lúc chờ."""

    turn: int
    origin: Answer  # câu đang mở, được gán số khi người dùng lưu nó lần đầu
    kind: str
    answer: Answer
    company: str
    about: str
    bank: list[tuple[str, str]]
    names: list[str]
    secrets: list[str]
    sent: dict[str, str] = field(default_factory=dict)
    spare: dict | None = None  # bản đầu tiên, khi nó quá dài và app hỏi lại

    @property
    def key(self) -> int:
        return _key(self.turn, self.origin)


class AnswerHelp(QObject):
    changed = Signal()

    def __init__(
        self,
        store: Store,
        draft: AnswerDraft,
        news_of: Callable[[int], list[str]],
        parent: QObject,
    ):
        super().__init__(parent)
        self._store, self._draft, self._news_of = store, draft, news_of
        self._found: dict[int, dict] = {}  # khóa của câu -> kết quả, hoặc lời báo
        self._asking: tuple[int, str] | None = None  # (lượt mở, việc) đang chờ đồng ý gửi
        self._request: _Request | None = None
        self._job = self._runner = None
        self._count = 0

    def _opened(self) -> tuple[int, Answer] | None:
        now = self._draft.snapshot()
        return (now["turn"], self._draft.at(now["turn"])) if now else None

    def snapshot(self) -> dict | None:
        if (opened := self._opened()) is None:
            return None
        turn, answer = opened
        # Nhờ AI lúc chưa lưu, rồi câu mới được lưu và có số
        found = self._found.get(_key(turn, answer)) or self._found.get(-turn)
        mine = self._request and self._request.key == _key(turn, answer)
        asking = self._asking and self._asking[0] == turn
        return {
            "busy": self._request.kind if mine else "",
            "elsewhere": bool(self._request) and not mine,
            "asking": self._asking[1] if asking else "",
            "provider": chosen_provider(self._store).label,
            "found": found,
        }

    # --- người dùng bấm ---
    def start(self, turn: int, kind: str) -> None:
        answer = self._draft.at(turn)
        if answer is None or kind not in es.WORK or self._job is not None:
            return
        has_text = bool(answer.text.strip())
        others = [a for a in self._store.answers() if a.id != answer.id]
        ready = {
            "review": has_text,
            "fit": has_text and 0 < answer.char_limit < es.count_chars(answer.text),
            "draft": has_text or bool(others),
        }
        if not answer.topic.strip() or not ready[kind]:
            return  # vỏ đã nói thiếu gì
        if self._store.get_setting(AGREED) != chosen_provider(self._store).label:
            self._asking = (turn, kind)
            self.changed.emit()
            return
        key = _key(turn, answer)
        secrets = everyones_hidden_words(self._store)
        if secrets is None:
            self._tell(key, t("Không đọc được Credential Manager nên app không gửi cho AI."))
            return
        accounts = {a.id: a for a in self._store.accounts()}
        account = accounts.get(answer.account_id)
        about = stored_page(self._store, account, self._news_of(account.id)).text if account else ""
        bank = others if kind == "draft" else []
        self._request = _Request(
            turn,
            answer,
            kind,
            replace(answer),
            account.name if account else "",
            about,
            [(a.topic, a.text) for a in bank],
            [
                f"{a.topic}, {accounts[a.account_id].name if a.account_id else t(COMMON)}"
                for a in bank
            ],
            secrets,
        )
        self._found.pop(key, None)
        self._found.pop(-turn, None)
        self._launch()

    def agree(self, turn: int, yes: bool) -> None:
        asking, self._asking = self._asking, None
        if yes and asking and asking[0] == turn:
            self._store.set_setting(AGREED, chosen_provider(self._store).label)
            self.start(*asking)
        self.changed.emit()

    def stop(self) -> None:
        if self._runner:
            self._runner.cancel()

    def close(self, turn: int) -> None:
        if answer := self._draft.at(turn):
            self._found.pop(_key(turn, answer), None)
            self._found.pop(-turn, None)
            self.changed.emit()

    def keep(self, turn: int) -> int | None:
        """Lưu bản AI viết thành một câu mới, để bản cũ còn nguyên."""
        answer, now = self._draft.at(turn), self.snapshot()
        text = now and now["found"] and now["found"].get("text")
        if not answer or not text:
            return None
        topic = answer.topic.strip() or t("Chưa ghi câu hỏi")
        return self._store.save_answer(None, answer.account_id, topic, text, answer.char_limit)

    def forget(self) -> None:
        """Dữ liệu vừa được thay, hoặc app đang đóng."""
        self.stop()
        self._request = self._asking = None
        self._found.clear()

    # --- gọi AI ---
    def _launch(self) -> None:
        request, limit = self._request, self._request.answer.char_limit
        span = f"{math.ceil(limit * es.LEAST_FULL)}〜{limit}字" if limit else "400字くらい"
        if request.kind == "review":
            span = f"{limit}字以内" if limit else "không có"
        before = request.spare["ban_viet"].strip() if request.spare else ""
        prompt = build_es(
            es.WORK[request.kind],
            request.company,
            request.about,
            request.bank,
            request.answer.topic,
            span,
            request.answer.text,
            request.secrets,
            before,
            es.count_chars(before) - limit,
        )
        request.sent = prompt.pages
        self._runner = make_runner(self._store)
        self._job = Job(
            request.key,
            chosen_provider(self._store),
            prompt,
            self._runner,
            lambda raw, kind=request.kind: es.read_well(raw, kind),
        )
        self._job.signals.done.connect(self._on_done)
        self._job.signals.failed.connect(self._on_failed)
        QThreadPool.globalInstance().start(self._job)
        self.changed.emit()

    def _on_done(self, _id: int, raw: str) -> None:
        self._job = self._runner = None
        if (request := self._request) is None:
            return
        found, limit = es.read(raw, request.kind), request.answer.char_limit

        def used(version: dict) -> int:
            return es.count_chars(version["ban_viet"].strip())

        if found and request.kind != "review":
            if request.spare is None and limit and used(found) > limit:
                request.spare = found
                self._launch()  # hỏi lại một lần, kèm số chữ thừa
                return
            if request.spare:
                found = min(found, request.spare, key=used)
        self._show(found or request.spare)

    def _on_failed(self, _id: int, error: str) -> None:
        self._job = self._runner = None
        if self._request is None:
            return
        if self._request.spare:
            self._show(self._request.spare)
        else:
            self._tell(self._request.key, translate(error))

    def _show(self, found: dict | None) -> None:
        request = self._request
        if found is None:
            text = t("AI trả lời không đúng mẫu nên app không dùng được. Bạn thử lại nhé.")
            self._tell(request.key, text)
            return
        names = {f"k{n}": name for n, name in enumerate(request.names, 1)}
        checked = es.check(request.kind, found, request.answer.text, request.sent, names)
        self._end(request.key, {"note": "", **checked})

    def _tell(self, key: int, text: str) -> None:
        self._end(key, {"note": text})

    def _end(self, key: int, result: dict) -> None:
        self._count += 1
        self._found[key] = {"id": self._count, **result}
        self._request = None
        self.changed.emit()
