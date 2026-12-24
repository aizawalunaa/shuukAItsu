"""Chữ đang gõ dở ở Kho ES và Hồ sơ. Gõ gì là tự lưu sau một nhịp ngắn.

Vỏ gửi từng lần gõ sang đây. Rời trang hoặc đóng app thì lưu ngay phần còn lại.
"""

from PySide6.QtCore import QObject, QTimer, Signal

from .. import person
from ..i18n import t
from ..store import Answer, Store

SAVE_MS = 400


class _Draft(QObject):
    saved = Signal()

    def __init__(self, store: Store, parent: QObject):
        super().__init__(parent)
        self._store = store
        self._timer = QTimer(self, singleShot=True, interval=SAVE_MS)
        self._timer.timeout.connect(self._save)
        self.saves = 0  # để lần lưu nào cũng báo lại cho vỏ, kể cả khi chữ quay về như cũ

    def flush(self) -> None:
        if self._timer.isActive():
            self._timer.stop()
            self._save()

    def _save(self) -> None:
        raise NotImplementedError


class AnswerDraft(_Draft):
    """Câu trả lời đang mở trong Kho ES. Câu mới chỉ vào store khi đã có cả câu hỏi và trả lời."""

    def __init__(self, store: Store, parent: QObject):
        super().__init__(store, parent)
        self._answer: Answer | None = None
        self._turn = 0  # tăng mỗi lần mở câu khác, để lần gõ gửi muộn không ghi nhầm câu

    def snapshot(self) -> dict | None:
        if (answer := self._answer) is None:
            return None
        whole = bool(answer.topic.strip() and answer.text.strip())
        return {
            "turn": self._turn,
            "saves": self.saves,
            "id": answer.id,
            "account": answer.account_id or 0,
            "topic": answer.topic,
            "limit": answer.char_limit,
            "text": answer.text,
            "state": t("Đã lưu") if whole else t("App lưu khi có cả câu hỏi và câu trả lời."),
        }

    def _open(self, answer: Answer | None) -> None:
        self.close()
        self._answer = answer
        self._turn += 1

    def open(self, answer_id: int) -> None:
        if any(a.id == answer_id for a in self._store.answers()):
            self._open(self._store.answer(answer_id))

    def new(self) -> None:
        self._open(Answer(0, None, "", "", 0, ""))

    def at(self, turn: int) -> Answer | None:
        """Câu đang mở, nếu vẫn là lần mở đó."""
        return self._answer if turn == self._turn else None

    def edit(self, turn: int, account_id: int, topic: str, limit: int, text: str) -> None:
        if self._answer is None or turn != self._turn:
            return
        known = {a.id for a in self._store.accounts()}
        self._answer.account_id = account_id if account_id in known else None
        self._answer.topic, self._answer.text = topic, text
        self._answer.char_limit = max(0, min(limit, 5000))
        self._timer.start()

    def save(self, turn: int) -> bool:
        """Người dùng bấm Lưu: lưu ngay, không chờ hết nhịp. Trả về đã nằm trong store hay chưa."""
        if self._answer is None or turn != self._turn:
            return False
        self._timer.stop()
        self._save()
        return bool(self._answer.id and self._answer.topic.strip() and self._answer.text.strip())

    def _save(self) -> None:
        self.saves += 1
        answer = self._answer
        if answer and answer.topic.strip() and answer.text.strip():
            answer.id = self._store.save_answer(
                answer.id or None,
                answer.account_id,
                answer.topic.strip(),
                answer.text.strip(),
                answer.char_limit,
            )
        self.saved.emit()

    def close(self) -> None:
        """Rời câu này. Đã viết trả lời mà chưa ghi câu hỏi thì vẫn giữ lại, không để mất chữ."""
        self.flush()
        answer, self._answer = self._answer, None
        if answer and not answer.topic.strip() and answer.text.strip():
            name = t("Chưa ghi câu hỏi")
            text, limit = answer.text.strip(), answer.char_limit
            self._store.save_answer(answer.id or None, answer.account_id, name, text, limit)

    def delete(self, answer_id: int) -> Answer | None:
        """Trả về câu vừa xóa, để hoàn tác được."""
        self.flush()
        if all(a.id != answer_id for a in self._store.answers()):
            return None
        answer = self._store.answer(answer_id)
        self._store.delete_answer(answer_id)
        if self._answer and self._answer.id == answer_id:
            self._answer = None
        return answer

    def forget(self) -> None:
        """Dữ liệu vừa được thay bằng bản sao lưu."""
        self._timer.stop()
        self._answer = None


class PersonDraft(_Draft):
    def __init__(self, store: Store, parent: QObject):
        super().__init__(store, parent)
        self.values: dict[str, str] = {}

    def load(self) -> None:
        self.flush()
        self.values = person.load(self._store)

    def edit(self, key: str, value: str) -> None:
        if key in (*person.KEYS, person.HOME_SAME):
            self.values[key] = value
            self._timer.start()

    def save(self) -> None:
        """Người dùng bấm Lưu: lưu ngay, không chờ hết nhịp."""
        self._timer.stop()
        self._save()

    def _save(self) -> None:
        self.saves += 1
        person.save(self._store, self.values)
        self.saved.emit()

    def forget(self) -> None:
        self._timer.stop()
        self.values = {}
