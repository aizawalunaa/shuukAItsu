"""SQLite: tài khoản (không có mật khẩu), thư mục, bản tóm tắt, sự kiện, chat, Kho ES, cài đặt."""

import contextlib
import re
import sqlite3
import unicodedata
from dataclasses import astuple, dataclass, field
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from .labels import guess_topic, guess_track, is_holiday, step_series
from .news import MAX_KNOWN, clean_lines, new_lines

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,  -- không dùng lại id: id gắn với profile và keyring
    name TEXT NOT NULL UNIQUE,
    url TEXT NOT NULL DEFAULT '',
    login_id TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    favorite INTEGER NOT NULL DEFAULT 0,
    last_viewed TEXT,
    login_fails INTEGER NOT NULL DEFAULT 0,
    terms_ok INTEGER NOT NULL DEFAULT 0    -- người dùng đã tự bấm nút login kèm đồng ý điều khoản
);
CREATE TABLE IF NOT EXISTS summaries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    page_title TEXT NOT NULL,
    provider TEXT NOT NULL,
    text TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,                 -- xem EVENT_KINDS
    day TEXT NOT NULL,                  -- YYYY-MM-DD
    time TEXT NOT NULL DEFAULT '',      -- HH:MM hoặc trống
    title TEXT NOT NULL,
    original TEXT NOT NULL DEFAULT '',  -- nguyên văn tiếng Nhật
    status TEXT NOT NULL DEFAULT 'open' -- open, done, hidden
);
CREATE TABLE IF NOT EXISTS top_pages (     -- trang đầu mypage, để biết có gì mới
    account_id INTEGER PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE,
    known TEXT NOT NULL,                   -- mọi dòng từng thấy, đã lọc ID và mật khẩu
    unread TEXT NOT NULL DEFAULT '',       -- dòng mới người dùng chưa xem
    summarized TEXT NOT NULL DEFAULT ''    -- dấu của nội dung đã tóm tắt gần nhất
);
CREATE TABLE IF NOT EXISTS mails (         -- thư app đã đọc trong hộp thư, chỉ giữ khóa
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    key TEXT NOT NULL,
    PRIMARY KEY (account_id, key)
);
CREATE TABLE IF NOT EXISTS answers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER REFERENCES accounts(id) ON DELETE SET NULL,  -- trống là dùng chung
    topic TEXT NOT NULL,
    text TEXT NOT NULL,
    char_limit INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS folders (       -- người dùng tự gom công ty, vd theo ngành
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    is_open INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS chats (         -- phiên chat với AI, của một công ty hoặc của Dashboard
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER REFERENCES accounts(id) ON DELETE CASCADE,  -- trống là hỏi về mọi công ty
    title TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
    role TEXT NOT NULL,                    -- user, ai
    text TEXT NOT NULL,                    -- đã lọc ID, mật khẩu, thông tin cá nhân
    caption TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

# Cột thêm sau khi đã có dữ liệu thật: CREATE TABLE IF NOT EXISTS không thêm cột vào bảng cũ
NEW_COLUMNS = (
    ("accounts", "stage", "TEXT NOT NULL DEFAULT ''"),  # xem STAGES
    ("accounts", "stage_hint", "TEXT NOT NULL DEFAULT ''"),  # AI gợi ý, chờ người dùng xác nhận
    ("accounts", "stage_rejected", "TEXT NOT NULL DEFAULT ''"),  # gợi ý người dùng đã bác
    ("accounts", "status_bun", "TEXT NOT NULL DEFAULT ''"),  # công ty đang nhận gì, theo khối
    ("accounts", "status_ri", "TEXT NOT NULL DEFAULT ''"),
    ("accounts", "registering", "INTEGER NOT NULL DEFAULT 0"),  # đang đăng ký, chưa có ID
    ("accounts", "folder_id", "INTEGER REFERENCES folders(id) ON DELETE SET NULL"),
    ("events", "moved_from", "INTEGER NOT NULL DEFAULT 0"),  # có thể là sự kiện này dời ngày
    ("events", "track", "TEXT NOT NULL DEFAULT ''"),  # xem labels.TRACKS
    ("events", "topic", "TEXT NOT NULL DEFAULT ''"),  # xem labels.TOPICS
    ("events", "doubt", "TEXT NOT NULL DEFAULT ''"),  # vì sao chưa chắc, xem labels.DOUBTS
    ("summaries", "data", "TEXT NOT NULL DEFAULT ''"),  # bản đã kiểm, xem digest.check
    ("events", "sorted_by_user", "INTEGER NOT NULL DEFAULT 0"),  # nhãn do người dùng chọn
)

STAGES = {
    "": "Chưa rõ",
    "entry": "プレエントリー",
    "es": "ES",
    "test": "Webテスト",
    "interview": "面接",
    "offer": "内定",
    "closed": "Đã dừng",
}


@lru_cache(maxsize=4096)
def _moment(day: str, time: str) -> datetime:
    """Nhớ lại kết quả: vỏ hỏi vài trăm lần mỗi lần vẽ, mà strptime chậm."""
    return datetime.strptime(f"{day} {time}", "%Y-%m-%d %H:%M")


@dataclass
class Account:
    id: int
    name: str
    url: str
    login_id: str = field(repr=False)  # không lộ khi in object
    note: str = ""
    favorite: bool = False
    last_viewed: str | None = None
    login_fails: int = 0
    terms_ok: bool = False
    stage: str = ""
    stage_hint: str = ""
    stage_rejected: str = ""
    status_bun: str = ""
    status_ri: str = ""
    registering: bool = False
    folder_id: int | None = None


@dataclass
class Folder:
    id: int
    name: str
    is_open: bool


EVERYONE = 0  # "công ty" của các phiên chat ở Dashboard. id thật bắt đầu từ 1


@dataclass
class Chat:
    id: int
    account_id: int  # hoặc EVERYONE
    title: str
    updated_at: str
    messages: list[tuple[str, str, str]] = field(default_factory=list)  # vai, chữ, chú thích


@dataclass
class Summary:
    id: int
    created_at: str
    page_title: str
    provider: str
    text: str
    data: str = ""  # JSON. Trống là bản tóm tắt cũ, chỉ có chữ


@dataclass
class Answer:
    id: int
    account_id: int | None
    topic: str
    text: str
    char_limit: int
    updated_at: str


EVENT_KINDS = {"deadline": "Hạn chót", "selection": "Tuyển chọn", "event": "Sự kiện"}


@dataclass
class Event:
    kind: str
    day: str
    time: str
    title: str
    original: str = ""
    id: int = 0
    account_id: int = 0
    status: str = "open"
    moved_from: int = 0
    track: str = ""
    topic: str = ""
    sorted_by_user: bool = False
    doubt: str = ""
    twin: int = 0  # số của việc đã lưu mà AI nói là cùng việc này. Không ghi vào bảng

    def when(self) -> datetime:
        """Không ghi giờ thì tính tới hết ngày."""
        return _moment(self.day, self.time or "23:59")

    def same_as(self, other: "Event") -> bool:
        """Cùng một việc, dù AI diễn đạt hơi khác giữa hai lần tóm tắt."""
        if (self.kind, self.day, self.time) != (other.kind, other.day, other.time):
            return False
        a, b = _squash(self.original), _squash(other.original)
        return bool(a and b and (a in b or b in a)) or _squash(self.title) == _squash(other.title)

    def is_twin_of(self, old: "Event") -> bool:
        """AI nói là cùng một việc. App chỉ tin khi loại, ngày, giờ và khối không trái nhau."""
        return (
            bool(self.twin)
            and self.twin == old.id
            and (self.kind, self.day) == (old.kind, old.day)
            and (self.time == old.time or not (self.time and old.time))
            and not (self.track and old.track and self.track != old.track)
        )

    def same_slot(self, old: "Event") -> bool:
        """Cùng nhóm, cùng ngày và cùng giờ bắt đầu: một công ty không tổ chức hai việc như vậy.

        Hạn chót thì không tính, vì nhiều hạn cùng rơi vào 23:59.
        """
        return (
            "deadline" not in (self.kind, old.kind)
            and bool(self.time)
            and (self.day, self.time, self.topic) == (old.day, old.time, old.topic)
            and not (self.track and old.track and self.track != old.track)
        )

    def maybe_moved(self, old: "Event") -> bool:
        """Cùng loại, cùng tên nhưng khác ngày giờ. Số trong tên bị bỏ vì có thể là ngày."""
        if self.kind != old.kind or (self.day, self.time) == (old.day, old.time):
            return False
        if self.track and old.track and self.track != old.track:
            return False  # ES của hai khối thường cùng tên, khác hạn
        pairs = ((self.original, old.original), (self.title, old.title))
        names = ((_dateless(a), _dateless(b)) for a, b in pairs)
        return any(a and a == b for a, b in names)


def _squash(text: str) -> str:
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text)).casefold()


def _dateless(text: str) -> str:
    """Bỏ số và thứ: "1月8日(金)まで" và "1月12日(火)まで" là cùng một tên."""
    text = re.sub(r"[(\[][月火水木金土日・祝]+[)\]]", "", unicodedata.normalize("NFKC", text))
    return re.sub(r"\d", "", _squash(text))


def _topic_of_series(event: Event, peers: list[Event]) -> str:
    """Vòng sau của intern thường không ghi chữ intern, nên theo nhóm của vòng khác cùng đợt."""
    series = step_series(event.original)
    if series and any(p.topic == "intern" and step_series(p.original) == series for p in peers):
        return "intern"
    return event.topic


# Các bước hay cùng một hạn. Hai việc nói hai bước khác nhau thì không phải là một
_STEPS = (r"エントリーシート|\bES\b", r"SPI|適性検査|テスト|\btest\b", r"面接|面談|phỏng vấn")


def _steps(event: Event) -> set[str]:
    """Theo tên việc, không rõ thì theo câu gốc: câu gốc hay nhắc cả đợt."""
    for text in (event.title, event.original):
        text = unicodedata.normalize("NFKC", text)
        if found := {step for step in _STEPS if re.search(step, text, re.I | re.A)}:
            return found
    return set()


def _bare(text: str) -> str:
    """Bỏ phần trong ngoặc, là phần AI hay lược khi chép câu gốc."""
    return _squash(re.sub(r"\([^()]*\)", "", unicodedata.normalize("NFKC", text)))


def _twins(events: list[Event]) -> list[Event]:
    """Các mục ghi lại lần nữa một việc đã có. Chỉ lấy khi rõ ràng, vì ẩn nhầm là sót hạn."""
    slots: dict[tuple, list[Event]] = {}
    for e in sorted(events, key=lambda e: e.id):
        slots.setdefault((e.account_id, e.kind, e.day, e.time, e.topic), []).append(e)
    again = []
    for slot in slots.values():
        for n, new in enumerate(slot):
            for old in slot[:n]:
                a, b = _bare(old.original), _bare(new.original)
                alone = new.kind == "deadline" and len(slot) == 2 and _steps(old) == _steps(new)
                if (
                    not (old.sorted_by_user or new.sorted_by_user)
                    and not new.same_as(old)  # app đã thấy giống mà vẫn ghi riêng: hai khóa
                    and not (old.track and new.track and old.track != new.track)
                    and (bool(a and b and (a in b or b in a)) or (alone and bool(_steps(old))))
                ):
                    again.append(new)
                    break
    return again


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


class Store:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self._db = sqlite3.connect(path)
        self._db.row_factory = sqlite3.Row
        try:
            self._db.execute("PRAGMA foreign_keys = ON")
            self._db.execute("PRAGMA secure_delete = ON")  # xóa là ghi đè lên chỗ cũ
            self._upgrade()
        except sqlite3.Error:
            self._db.close()  # Windows không cho đổi tên file còn đang mở
            raise

    def _upgrade(self) -> None:
        """Thêm bảng, cột còn thiếu. Chạy khi mở app và sau khi khôi phục bản sao lưu cũ."""
        self._db.executescript(SCHEMA)
        self._let_chats_have_no_company()
        for table, column, kind in NEW_COLUMNS:
            if column not in {r["name"] for r in self._db.execute(f"PRAGMA table_info({table})")}:
                self._db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")
        for row in self._db.execute("SELECT id, title, original FROM events WHERE topic = ''"):
            text = f"{row['title']}\n{row['original']}"
            self._db.execute(
                "UPDATE events SET track = ?, topic = ? WHERE id = ?",
                (guess_track(text), guess_topic(text), row["id"]),
            )
        if not self.get_setting("steps_sorted"):  # một lần, trên các nhãn app từng đoán
            for event in (events := self.events()):
                if event.topic == "senko" and not event.sorted_by_user:
                    peers = [e for e in events if e.account_id == event.account_id]
                    self._db.execute(
                        "UPDATE events SET topic = ? WHERE id = ?",
                        (_topic_of_series(event, peers), event.id),
                    )
            self._db.execute("INSERT OR REPLACE INTO settings VALUES ('steps_sorted', '1')")
        # Một lần: các bản trước ghi cả ngày công ty nghỉ và ghi trùng một việc hai lần
        if not self.get_setting("events_tidied"):
            seen: list[Event] = []
            for event in self.events():
                if event.status != "open":
                    continue
                if is_holiday(event.original, event.title) or any(
                    old.account_id == event.account_id and event.same_slot(old) for old in seen
                ):
                    self._db.execute(
                        "UPDATE events SET status = 'hidden' WHERE id = ?", (event.id,)
                    )
                else:
                    seen.append(event)
            self._db.execute("INSERT OR REPLACE INTO settings VALUES ('events_tidied', '1')")
        # Một lần: ở bản trước, AI đọc lại mà viết khác đi là app ghi thêm một dòng
        if not self.get_setting("twins_tidied"):
            for event in _twins([e for e in self.events() if e.status == "open"]):
                self._db.execute("UPDATE events SET status = 'hidden' WHERE id = ?", (event.id,))
            self._db.execute("INSERT OR REPLACE INTO settings VALUES ('twins_tidied', '1')")
        # Một lần: bản trước gửi thư cho AI bị thiếu dòng, nên quên hết để đọc lại
        if not self.get_setting("mails_reread"):
            self._db.execute("DELETE FROM mails")
            self._db.execute("INSERT OR REPLACE INTO settings VALUES ('mails_reread', '1')")
        self._db.commit()

    def _let_chats_have_no_company(self) -> None:
        """Bảng chats của bản trước bắt buộc có công ty. SQLite không bỏ được NOT NULL, phải chép
        sang bảng mới. Tắt khóa ngoại trong lúc đó, không thì xóa bảng cũ là mất hết tin nhắn."""
        columns = {r["name"]: r for r in self._db.execute("PRAGMA table_info(chats)")}
        if not columns["account_id"]["notnull"]:
            return
        self._db.commit()
        self._db.execute("PRAGMA foreign_keys = OFF")
        try:
            with self._db:
                self._db.execute("BEGIN")
                self._db.execute(
                    "CREATE TABLE chats_new (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                    "account_id INTEGER REFERENCES accounts(id) ON DELETE CASCADE, "
                    "title TEXT NOT NULL, updated_at TEXT NOT NULL)"
                )
                self._db.execute(
                    "INSERT INTO chats_new SELECT id, account_id, title, updated_at FROM chats"
                )
                self._db.execute("DROP TABLE chats")
                self._db.execute("ALTER TABLE chats_new RENAME TO chats")
        finally:
            self._db.execute("PRAGMA foreign_keys = ON")

    def close(self) -> None:
        self._db.close()

    # --- khôi phục ---
    def restore_from(self, path: Path, renumber=None) -> None:
        """Thay toàn bộ dữ liệu bằng một bản sao lưu. Người gọi đã kiểm tra bản đó không hỏng.

        renumber(công ty trong file, công ty đang có, dấu máy của file, số trống đầu tiên) trả về
        số cũ -> số mới, xem moving.py.
        """
        here, last = self.accounts(), self.last_id()
        fails = {a.id: a.login_fails for a in here}
        waiting = self.get_setting("profiles_to_delete").split()
        with contextlib.closing(
            sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
        ) as old:
            old.backup(self._db)
        self._upgrade()
        if renumber:
            marker, last = self.get_setting("machine"), max(last, self.last_id())
            if numbers := renumber(self.accounts(), here, marker, last + 1):
                # Danh sách chờ xóa trong file có thể nói về thư mục của máy khác
                self.set_setting("profiles_to_delete", "")
                self.renumber(numbers)
            self._set_last_id(max(last, self.last_id()))
        self.after_restore(fails, waiting)

    def last_id(self) -> int:
        """Số lớn nhất từng cấp cho một công ty, kể cả công ty đã xóa."""
        row = self._db.execute("SELECT MAX(seq) FROM sqlite_sequence WHERE name = 'accounts'")
        most = self._db.execute("SELECT MAX(id) FROM accounts").fetchone()[0]
        return max(row.fetchone()[0] or 0, most or 0)

    def _set_last_id(self, number: int) -> None:
        with self._db:
            self._db.execute("DELETE FROM sqlite_sequence WHERE name = 'accounts'")
            self._db.execute("INSERT INTO sqlite_sequence VALUES ('accounts', ?)", (number,))

    def renumber(self, numbers: dict[int, int]) -> None:
        """Đổi số thứ tự công ty ở mọi bảng, trong một lần ghi: hoặc xong hết, hoặc không đổi gì."""
        numbers = {old: new for old, new in numbers.items() if old != new}
        if not numbers:
            return
        tables = self._db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
        columns = [("accounts", "id")]
        for table in (r["name"] for r in tables):
            for key in self._db.execute(f'PRAGMA foreign_key_list("{table}")').fetchall():
                if key["table"] == "accounts":
                    columns.append((table, key["from"]))
        # Hai lượt, vì số mới của công ty này có thể là số cũ của công ty kia
        steps = [(old, -new) for old, new in numbers.items()]
        steps += [(-new, new) for new in numbers.values()]
        hidden = self.get_setting("view_hidden").split()
        last = self.last_id()
        self._db.commit()
        with self._db:
            self._db.execute("BEGIN")
            self._db.execute("PRAGMA defer_foreign_keys = ON")
            for old, new in steps:
                for table, column in columns:
                    self._db.execute(
                        f'UPDATE "{table}" SET {column} = ? WHERE {column} = ?', (new, old)
                    )
            self._db.execute(
                "INSERT OR REPLACE INTO settings VALUES ('view_hidden', ?)",
                (" ".join(str(numbers.get(int(i), i)) for i in hidden),),
            )
        self._set_last_id(max(last, self.last_id()))

    def after_restore(self, fails: dict[int, int], waiting: list[str]) -> None:
        """Bản cũ không biết những gì xảy ra sau nó. Giữ phần liên quan tới an toàn đăng nhập."""
        accounts = {a.id: a for a in self.accounts()}
        for account_id, count in fails.items():
            if account_id in accounts and count > accounts[account_id].login_fails:
                self.update(account_id, login_fails=count)
        waiting = {*waiting, *self.get_setting("profiles_to_delete").split()}
        waiting -= {str(account_id) for account_id in accounts}
        self.set_setting("profiles_to_delete", " ".join(sorted(waiting, key=int)))
        # id gắn với mật khẩu và cookie. Nhảy cóc để công ty thêm sau này không nhận nhầm id, tức là
        # nhận nhầm mật khẩu, của một công ty được thêm sau bản sao lưu.
        self._set_last_id(self.last_id() + 1000)

    # --- tài khoản ---
    @staticmethod
    def _account(row: sqlite3.Row) -> Account:
        data = dict(row)
        data["favorite"] = bool(data["favorite"])
        data["terms_ok"] = bool(data["terms_ok"])
        data["registering"] = bool(data["registering"])
        return Account(**data)

    def accounts(self) -> list[Account]:
        rows = self._db.execute("SELECT * FROM accounts ORDER BY favorite DESC, id")
        return [self._account(r) for r in rows]

    def account(self, account_id: int) -> Account:
        row = self._db.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
        if row is None:
            raise KeyError(account_id)
        return self._account(row)

    def find(self, name: str) -> Account | None:
        row = self._db.execute("SELECT * FROM accounts WHERE name = ?", (name,)).fetchone()
        return self._account(row) if row else None

    def add(self, name: str, url: str = "", login_id: str = "", note: str = "") -> int:
        with self._db:
            cursor = self._db.execute(
                "INSERT INTO accounts (name, url, login_id, note) VALUES (?, ?, ?, ?)",
                (name, url, login_id, note),
            )
        return cursor.lastrowid

    def update(self, account_id: int, **fields: object) -> None:
        allowed = {
            "name", "url", "login_id", "note", "favorite", "last_viewed", "login_fails", "terms_ok",
            "stage", "stage_hint", "stage_rejected", "status_bun", "status_ri",
            "registering", "folder_id",
        }  # fmt: skip
        if unknown := set(fields) - allowed:
            raise ValueError(f"cột lạ: {unknown}")
        columns = ", ".join(f"{name} = ?" for name in fields)
        with self._db:
            self._db.execute(
                f"UPDATE accounts SET {columns} WHERE id = ?", (*fields.values(), account_id)
            )

    def delete(self, account_id: int) -> None:
        with self._db:
            self._db.execute("DELETE FROM accounts WHERE id = ?", (account_id,))
        with contextlib.suppress(sqlite3.Error):  # hết đĩa thì thôi, phần xóa đã xong
            self._db.execute("VACUUM")  # chỗ trống từ những bản app chưa ghi đè khi xóa

    def suggest_stage(self, account_id: int, stage: str) -> None:
        """AI chỉ gợi ý. Gợi ý đã bị người dùng bác thì không hỏi lại."""
        account = self.account(account_id)
        if stage == "entry" and not account.stage:
            return  # có mypage thì đương nhiên đã プレエントリー, xem stages()
        if stage and stage in STAGES and stage not in (account.stage, account.stage_rejected):
            self.update(account_id, stage_hint=stage)

    def stages(self) -> dict[int, str]:
        """Bước để hiện. Chưa ai chọn mà app đã vào được mypage thì là đã プレエントリー."""
        entered = {r["account_id"] for r in self._db.execute("SELECT account_id FROM top_pages")}
        return {a.id: a.stage or ("entry" if a.id in entered else "") for a in self.accounts()}

    def set_stage(self, account_id: int, stage: str) -> None:
        self.update(account_id, stage=stage, stage_hint="", stage_rejected="")

    def reject_stage_hint(self, account_id: int) -> None:
        hint = self.account(account_id).stage_hint
        self.update(account_id, stage_hint="", stage_rejected=hint)

    # --- thư mục công ty ---
    def folders(self) -> list[Folder]:
        rows = self._db.execute("SELECT * FROM folders ORDER BY id")
        return [Folder(r["id"], r["name"], bool(r["is_open"])) for r in rows]

    def save_folder(self, folder_id: int | None, name: str, members: set[int]) -> int:
        """Tạo hoặc sửa một thư mục. members: đúng những công ty nằm trong đó sau khi lưu."""
        with self._db:
            if folder_id is None:
                folder_id = self._db.execute(
                    "INSERT INTO folders (name) VALUES (?)", (name,)
                ).lastrowid
            else:
                self._db.execute("UPDATE folders SET name = ? WHERE id = ?", (name, folder_id))
                self._db.execute(
                    "UPDATE accounts SET folder_id = NULL WHERE folder_id = ?", (folder_id,)
                )
            self._db.executemany(
                "UPDATE accounts SET folder_id = ? WHERE id = ?", [(folder_id, i) for i in members]
            )
        return folder_id

    def open_folder(self, folder_id: int, is_open: bool) -> None:
        with self._db:
            self._db.execute("UPDATE folders SET is_open = ? WHERE id = ?", (is_open, folder_id))

    def delete_folder(self, folder_id: int) -> None:
        """Chỉ bỏ thư mục. Các công ty bên trong trở về danh sách chung."""
        with self._db:
            self._db.execute("DELETE FROM folders WHERE id = ?", (folder_id,))

    # --- trang đầu mypage ---
    def record_top_page(self, account_id: int, text: str) -> list[str]:
        """Ghi nhận nội dung vừa đọc, trả về dòng mới. Lần đầu thì chưa có gì để so."""
        row = self._db.execute(
            "SELECT known, unread FROM top_pages WHERE account_id = ?", (account_id,)
        ).fetchone()
        known = row["known"].split("\n") if row else []
        added = new_lines(known, text)
        if not added:
            return []
        # Dòng đang có trên trang xếp cuối: khi đầy thì bỏ tin cũ, không bỏ menu cố định
        current = dict.fromkeys(clean_lines(text))
        known = [line for line in known if line not in current]
        known = "\n".join([*known, *current][-MAX_KNOWN:])
        with self._db:
            if row is None:
                self._db.execute(
                    "INSERT INTO top_pages (account_id, known) VALUES (?, ?)", (account_id, known)
                )
                return []
            unread = "\n".join(filter(None, [row["unread"], *added]))
            self._db.execute(
                "UPDATE top_pages SET known = ?, unread = ? WHERE account_id = ?",
                (known, unread, account_id),
            )
        return added

    def unread_news(self) -> dict[int, list[str]]:
        rows = self._db.execute("SELECT account_id, unread FROM top_pages WHERE unread != ''")
        return {r["account_id"]: r["unread"].split("\n") for r in rows}

    def take_news(self, account_id: int) -> list[str]:
        """Lấy tin mới để hiện cho người dùng, và coi như đã xem."""
        news = self.unread_news().get(account_id, [])
        with self._db:
            self._db.execute("UPDATE top_pages SET unread = '' WHERE account_id = ?", (account_id,))
        return news

    def summarized_mark(self, account_id: int) -> str:
        row = self._db.execute(
            "SELECT summarized FROM top_pages WHERE account_id = ?", (account_id,)
        ).fetchone()
        return row["summarized"] if row else ""

    def mark_summarized(self, account_id: int, mark: str) -> None:
        with self._db:
            self._db.execute(
                "UPDATE top_pages SET summarized = ? WHERE account_id = ?", (mark, account_id)
            )

    def forget_top_page(self, account_id: int) -> None:
        with self._db:
            self._db.execute("DELETE FROM top_pages WHERE account_id = ?", (account_id,))
            self._db.execute("DELETE FROM mails WHERE account_id = ?", (account_id,))

    def known_mails(self, account_id: int) -> set[str]:
        rows = self._db.execute("SELECT key FROM mails WHERE account_id = ?", (account_id,))
        return {r["key"] for r in rows}

    def mark_mails(self, account_id: int, keys: list[str]) -> None:
        with self._db:
            self._db.executemany(
                "INSERT OR IGNORE INTO mails VALUES (?, ?)", [(account_id, key) for key in keys]
            )

    # --- bản tóm tắt ---
    def add_summary(
        self, account_id: int, page_title: str, provider: str, text: str, data: str = ""
    ) -> None:
        with self._db:
            self._db.execute(
                "INSERT INTO summaries (account_id, created_at, page_title, provider, text, data)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (account_id, now(), page_title, provider, text, data),
            )

    def summaries(self, account_id: int) -> list[Summary]:
        rows = self._db.execute(
            "SELECT id, created_at, page_title, provider, text, data FROM summaries"
            " WHERE account_id = ? ORDER BY id DESC",
            (account_id,),
        )
        return [Summary(**dict(r)) for r in rows]

    def last_summaries(self) -> dict[int, str]:
        """Lần tóm tắt gần nhất của từng công ty."""
        rows = self._db.execute("SELECT account_id, MAX(created_at) FROM summaries GROUP BY 1")
        return {row[0]: row[1] for row in rows}

    # --- sự kiện ---
    def events(self, account_id: int | None = None) -> list[Event]:
        """Xếp theo thời gian, gồm cả sự kiện đã xong và đã ẩn."""
        rows = self._db.execute(
            "SELECT * FROM events WHERE ? IS NULL OR account_id = ?"
            " ORDER BY day, CASE time WHEN '' THEN '24:00' ELSE time END, id",
            (account_id, account_id),
        )
        return [Event(**dict(r)) for r in rows]

    def add_events(
        self, account_id: int, events: list[Event], find_moves: bool = False
    ) -> list[Event]:
        """Bỏ qua sự kiện đã có, kể cả cái người dùng đã đánh dấu xong hoặc đã ẩn.

        Sự kiện đã có chỉ được cập nhật nhãn khối, nhóm. Trả về các sự kiện mới.

        find_moves: sự kiện cũ còn mở mà lần này không thấy nữa, trong khi có sự kiện cùng tên ở
        ngày khác, thì ghi lại để hỏi người dùng có phải bị dời ngày không.
        """
        known, added = self.events(account_id), []
        met: dict[int, str] = {}  # vị trí trong known -> khối của sự kiện vừa khớp với nó
        gone = [
            old
            for old in known
            if find_moves
            and old.status == "open"
            and old.when() >= datetime.now()
            and not any(event.same_as(old) or event.is_twin_of(old) for event in events)
        ]
        with self._db:
            for event in events:
                if not event.topic:
                    event.topic = guess_topic(f"{event.title}\n{event.original}")
                    if event.topic == "senko":
                        event.topic = _topic_of_series(event, [*known, *events])
                # Hai khối cùng nộp ES một ngày thì là hai việc, không gộp vào một sự kiện cũ.
                # Hai khóa cùng ngày có thể trùng cả câu gốc, nên trong một lần đọc thì xét cả tên
                same = [
                    i
                    for i, old in enumerate(known)
                    if (
                        event.same_as(old)
                        and not (met.get(i) and event.track and met[i] != event.track)
                        and not (i in met and _squash(event.title) != _squash(old.title))
                    )
                    or (find_moves and i not in met and event.same_slot(old))
                    or (i not in met and event.is_twin_of(old))
                ]
                if same:
                    name = _squash(event.title)
                    i = min(
                        same,
                        key=lambda i: (
                            known[i].track != event.track,
                            _squash(known[i].title) != name,
                        ),
                    )
                    met[i] = event.track
                    self._relabel(known[i], event)
                    continue
                source = next(
                    (old for old in gone if event.twin == old.id or event.maybe_moved(old)), None
                )
                if source:
                    gone.remove(source)
                moved_from = source.id if source else 0
                self._db.execute(
                    "INSERT INTO events (account_id, kind, day, time, title, original, moved_from,"
                    " track, topic, sorted_by_user, doubt)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (account_id, event.kind, event.day, event.time, event.title, event.original,
                     moved_from, event.track, event.topic, event.sorted_by_user, event.doubt),
                )  # fmt: skip
                met[len(known)] = event.track
                known.append(event)
                added.append(event)
        return added

    def _relabel(self, old: Event, new: Event) -> None:
        """AI đọc cả trang nên nhãn mới đáng tin hơn nhãn đoán, nhưng không hơn người dùng."""
        if old.id and old.doubt and not new.doubt:  # lần này đã thấy câu gốc
            old.doubt = ""
            self._db.execute("UPDATE events SET doubt = '' WHERE id = ?", (old.id,))
        if old.sorted_by_user or not old.id:
            return
        old.track = new.track or old.track
        # Trang con có thể chỉ ghi "vòng 2", không nhắc tới intern
        if new.topic != "other" and (old.topic, new.topic) != ("intern", "senko"):
            old.topic = new.topic
        self._db.execute(
            "UPDATE events SET track = ?, topic = ? WHERE id = ?", (old.track, old.topic, old.id)
        )

    def set_event_labels(self, event_id: int, track: str, topic: str) -> None:
        with self._db:
            self._db.execute(
                "UPDATE events SET track = ?, topic = ?, sorted_by_user = 1 WHERE id = ?",
                (track, topic, event_id),
            )

    def set_event_status(self, event_id: int, status: str) -> None:
        with self._db:
            self._db.execute("UPDATE events SET status = ? WHERE id = ?", (status, event_id))

    def answer_move(self, event_id: int, moved: bool) -> None:
        """Đúng là dời ngày thì ẩn sự kiện cũ. Không xóa, để lần tóm tắt sau không thêm lại."""
        with self._db:
            if moved:
                self._db.execute(
                    "UPDATE events SET status = 'hidden'"
                    " WHERE id = (SELECT moved_from FROM events WHERE id = ?)",
                    (event_id,),
                )
            self._db.execute("UPDATE events SET moved_from = 0 WHERE id = ?", (event_id,))

    # --- phiên chat ---
    def chats(self, account_id: int) -> list[Chat]:
        """Các phiên của một công ty hoặc EVERYONE, mới dùng đứng đầu, chưa kèm nội dung."""
        rows = self._db.execute(
            "SELECT * FROM chats WHERE account_id IS ? ORDER BY updated_at DESC, id DESC",
            (account_id or None,),
        )
        return [Chat(**{**r, "account_id": account_id}) for r in rows]

    def chat(self, chat_id: int) -> Chat | None:
        row = self._db.execute("SELECT * FROM chats WHERE id = ?", (chat_id,)).fetchone()
        if row is None:
            return None
        rows = self._db.execute(
            "SELECT role, text, caption FROM chat_messages WHERE chat_id = ? ORDER BY id",
            (chat_id,),
        )
        owner = row["account_id"] or EVERYONE
        return Chat(**{**row, "account_id": owner}, messages=[tuple(r) for r in rows])

    def add_chat(self, account_id: int, title: str) -> int:
        with self._db:
            cursor = self._db.execute(
                "INSERT INTO chats (account_id, title, updated_at) VALUES (?, ?, ?)",
                (account_id or None, title, now()),
            )
        return cursor.lastrowid

    def add_chat_message(self, chat_id: int, role: str, text: str, caption: str = "") -> None:
        with self._db:
            self._db.execute(
                "INSERT INTO chat_messages (chat_id, role, text, caption) VALUES (?, ?, ?, ?)",
                (chat_id, role, text, caption),
            )
            self._db.execute("UPDATE chats SET updated_at = ? WHERE id = ?", (now(), chat_id))

    def rename_chat(self, chat_id: int, title: str) -> None:
        with self._db:
            self._db.execute("UPDATE chats SET title = ? WHERE id = ?", (title, chat_id))

    def delete_chat(self, chat_id: int) -> None:
        with self._db:
            self._db.execute("DELETE FROM chats WHERE id = ?", (chat_id,))

    def put_back_chat(self, chat: Chat) -> None:
        """Hoàn tác việc xóa: cùng id, cùng nội dung."""
        with self._db:
            self._db.execute(
                "INSERT INTO chats (id, account_id, title, updated_at) VALUES (?, ?, ?, ?)",
                (chat.id, chat.account_id or None, chat.title, chat.updated_at),
            )
            self._db.executemany(
                "INSERT INTO chat_messages (chat_id, role, text, caption) VALUES (?, ?, ?, ?)",
                [(chat.id, *message) for message in chat.messages],
            )

    # --- câu trả lời ES ---
    def answers(self) -> list[Answer]:
        rows = self._db.execute("SELECT * FROM answers ORDER BY updated_at DESC, id DESC")
        return [Answer(**dict(r)) for r in rows]

    def answer(self, answer_id: int) -> Answer:
        row = self._db.execute("SELECT * FROM answers WHERE id = ?", (answer_id,)).fetchone()
        return Answer(**dict(row))

    def save_answer(
        self, answer_id: int | None, account_id: int | None, topic: str, text: str, char_limit: int
    ) -> int:
        values = (account_id, topic, text, char_limit, now())
        with self._db:
            if answer_id:
                self._db.execute(
                    "UPDATE answers SET account_id = ?, topic = ?, text = ?, char_limit = ?,"
                    " updated_at = ? WHERE id = ?",
                    (*values, answer_id),
                )
                return answer_id
            return self._db.execute(
                "INSERT INTO answers (account_id, topic, text, char_limit, updated_at)"
                " VALUES (?, ?, ?, ?, ?)",
                values,
            ).lastrowid

    def delete_answer(self, answer_id: int) -> None:
        with self._db:
            self._db.execute("DELETE FROM answers WHERE id = ?", (answer_id,))

    def put_back_answer(self, answer: Answer) -> None:
        """Hoàn tác việc xóa: cùng id, cùng ngày sửa."""
        with self._db:
            self._db.execute(
                "INSERT INTO answers (id, account_id, topic, text, char_limit, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                astuple(answer),
            )

    # --- cài đặt ---
    def get_setting(self, key: str, default: str = "") -> str:
        row = self._db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self._db:
            self._db.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (key, value))
