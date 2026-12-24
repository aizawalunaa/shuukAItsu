"""Người dùng đang muốn xem gì: khối nào, công ty nào. Dùng chung cho dashboard, sidebar, lịch."""

from dataclasses import dataclass

from .i18n import t
from .labels import TRACKS
from .store import Account, Event, Store


@dataclass(frozen=True)
class View:
    track: str = ""  # trống là cả hai khối
    hidden: frozenset[int] = frozenset()  # lưu công ty bị bỏ chọn, để công ty mới thêm luôn hiện

    @classmethod
    def load(cls, store: Store) -> "View":
        track = store.get_setting("view_track")
        hidden = store.get_setting("view_hidden").split()
        return cls(track if track in TRACKS else "", frozenset(int(i) for i in hidden))

    def save(self, store: Store) -> None:
        store.set_setting("view_track", self.track)
        store.set_setting("view_hidden", " ".join(str(i) for i in sorted(self.hidden)))

    def in_track(self, event: Event) -> bool:
        """Việc không rõ khối thì luôn hiện: thà thừa còn hơn sót hạn chót."""
        return not self.track or event.track in ("", self.track)

    def status(self, account: Account) -> str:
        """Công ty đang nhận gì, với khối đang chọn."""
        texts = {"bun": account.status_bun, "ri": account.status_ri}
        if self.track:
            return texts[self.track]
        if texts["bun"] == texts["ri"]:
            return texts["bun"]
        return ". ".join(f"{t(TRACKS[key])}: {text}" for key, text in texts.items() if text)

    def shows(self, event: Event) -> bool:
        return event.account_id not in self.hidden and self.in_track(event)
