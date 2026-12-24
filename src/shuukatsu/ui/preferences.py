"""Phần không vẽ của trang Cài đặt trong vỏ mới. Đổi gì là lưu ngay, không có nút OK."""

import json
import sqlite3
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from .. import ai, backup, errors, i18n, tidy, trial
from ..ai_api import clean_address, host
from ..i18n import moment, t, translate
from ..prompt import TEST, rules
from ..store import Store
from . import language, theme
from .ai_job import Job, LoadModels, chosen_provider, closest_model, make_runner
from .api_dialog import ApiDialog

WAITS = (60, 120, 180, 300, 600, 900)  # giây
LISTED_BY = {"gemini": "agy", "codex": "codex"}  # lệnh cho biết có những model nào
WEIGH_AGAIN_MS = 1500  # trình duyệt dọn cache của các trang đang mở ở luồng khác


class _Weighed(QObject):
    done = Signal(int)


class _Weigh(QRunnable):
    """Cộng dung lượng cache ở luồng phụ: ổ đĩa chậm thì có thể mất vài giây."""

    def __init__(self):
        super().__init__()
        self.setAutoDelete(False)
        self.signals = _Weighed()

    def run(self) -> None:
        self.signals.done.emit(tidy.cache_size())


class Preferences(QObject):
    changed = Signal()
    language_changed = Signal()
    said = Signal(str)
    restore_requested = Signal(object)  # Path
    clear_requested = Signal()

    def __init__(self, store: Store, window):
        super().__init__(window)
        self._store, self._window = store, window
        self._pool = QThreadPool(self)
        self._job: Job | None = None
        self._loader: LoadModels | None = None
        self._runners: list[ai.Runner] = []
        self._models: dict[str, dict[str, str]] = {}  # AI -> các model đã hỏi được
        self._asking = ""  # đang hỏi model của AI nào
        self._note = ("", "")  # câu dưới phần AI, và loại: "", good, bad
        self._weigher: _Weigh | None = None
        self._over = False
        self._cache: int | None = None  # byte, None: chưa cộng xong

    # --- cho vỏ ---
    def snapshot(self) -> dict:
        get = self._store.get_setting
        provider, address = self._provider(), clean_address(get("api_url"))
        wait = int(get("ai_timeout", str(ai.TIMEOUT)))
        copies = backup.existing(self._store.path)
        newest = datetime.strptime(copies[0].stem[-15:], "%Y%m%d-%H%M%S") if copies else None
        models, model = self._known_models(), self._model()
        return {
            "language": i18n.language(),
            "languages": list(i18n.LANGUAGES.items()),
            "theme": get("theme"),
            "themes": [(key, t(label)) for key, label in theme.CHOICES.items()],
            "provider": provider,
            "providers": list(ai.PROVIDERS.items()),
            # Chỉ tên máy chủ và model. Địa chỉ đầy đủ và key nằm lại trong hộp thoại Qt
            "api": {"host": host(address), "model": get("api_model")} if address else None,
            "model": model,
            "models": [(key, t(name)) for key, name in ({model: model} | models).items()],
            "loading": self._loader is not None,
            "timeout": str(wait),
            "waits": [
                (str(s), t("{n} phút", n=s // 60) if s % 60 == 0 else t("{n} giây", n=s))
                for s in sorted({*WAITS, wait})
            ],
            "testing": self._job is not None,
            "note": {"text": self._note[0], "tone": self._note[1]},
            "folder": str(self._store.path.parent),
            "newest": moment(newest) if newest else "",
            "keep": backup.KEEP,
            "cache": "" if self._cache is None else f"{self._cache / tidy.MB:.0f} MB",
            "cacheLimit": get("cache_mb", str(tidy.USUAL_CACHE_MB)),
            "cacheLimits": [(str(n), f"{n} MB") for n in tidy.CACHE_MB],
            "scanDays": get("scan_days", str(tidy.USUAL_SCAN_DAYS)),
            "scanChoices": [
                (str(n), t("{n} ngày", n=n) if n else t("Không tự xóa")) for n in tidy.SCAN_DAYS
            ],
        }

    def _provider(self) -> str:
        chosen = self._store.get_setting("ai_provider", ai.DEFAULT_PROVIDER)
        return chosen if chosen in ai.PROVIDERS else ai.DEFAULT_PROVIDER

    def _model(self) -> str:
        provider = self._provider()
        usual = ai.DEFAULT_GEMINI_MODEL if provider == "gemini" else ""
        return self._store.get_setting(f"{provider}_model") or usual

    def _known_models(self) -> dict[str, str]:
        """Danh sách của lần trước, để có ngay cái mà chọn trong lúc hỏi lại."""
        provider = self._provider()
        if provider == "claude":
            return ai.CLAUDE_MODELS
        if provider == "api":
            return {}  # chọn trong hộp thoại nối AI
        saved = json.loads(self._store.get_setting(f"{provider}_models") or "{}")
        models = self._models.get(provider) or saved
        if provider == "codex":
            return {"": "Mặc định của Codex"} | models
        return models or {ai.DEFAULT_GEMINI_MODEL: "Gemini Hydrogen (Medium)"}

    # --- đổi ---
    def set(self, name: str, value: str) -> None:
        allowed = {
            "language": i18n.LANGUAGES,
            "theme": theme.CHOICES,
            "provider": ai.PROVIDERS,
            "model": self._known_models(),
            "timeout": [str(s) for s in WAITS],
            "cache_mb": map(str, tidy.CACHE_MB),
            "scan_days": map(str, tidy.SCAN_DAYS),
        }
        if value not in allowed.get(name, ()):
            return
        if name == "language":
            self._store.set_setting(language.SETTING, value)
            language.choose(QApplication.instance(), value)
            self.language_changed.emit()
        elif name == "theme":
            self._store.set_setting("theme", value)
            theme.choose(QApplication.instance(), value)
        elif name in ("cache_mb", "scan_days"):
            self._store.set_setting(name, value)
        else:
            self._note = ("", "")
            key = {"provider": "ai_provider", "timeout": "ai_timeout"}.get(name)
            self._store.set_setting(key or f"{self._provider()}_model", value)
            self.load_models()
        self.changed.emit()

    def load_models(self) -> None:
        """Hỏi mỗi AI một lần. Lần trước không được thì mở lại trang là hỏi lại."""
        provider = self._provider()
        if provider not in LISTED_BY or provider in self._models or self._loader is not None:
            return
        self._runners.append(runner := ai.Runner(60))
        self._asking = provider
        self._loader = LoadModels(runner, provider)
        self._loader.signals.done.connect(self._on_models)
        self._pool.start(self._loader)
        self.changed.emit()

    def _on_models(self, models: dict[str, str] | None) -> None:
        self._loader, asked = None, self._asking
        program = LISTED_BY[asked]
        if models is None:
            if asked == self._provider():
                text = t(
                    "Không lấy được danh sách model từ {name}. "
                    "Mở lại trang Cài đặt để thử lần nữa.",
                    name=program,
                )
                self._note = (text, "bad")
        else:
            self._models[asked] = models
            self._store.set_setting(f"{asked}_models", json.dumps(models))
            usual = ai.DEFAULT_GEMINI_MODEL if asked == "gemini" else ""
            old = self._store.get_setting(f"{asked}_model") or usual
            if old and old not in models:
                new = closest_model(old, models)
                self._store.set_setting(f"{asked}_model", new)
                text = t(
                    "{name} không có model {old} nên app đổi sang {new}.",
                    name=program,
                    old=old,
                    new=models[new],
                )
                self._note = (text, "")
        self.changed.emit()
        if asked != self._provider():  # người dùng đã đổi AI trong lúc chờ
            self.load_models()

    def ask_api(self) -> None:
        if ApiDialog(self._window, self._store).exec():
            self._note = ("", "")
            self.changed.emit()

    def test_ai(self) -> None:
        """Gửi một câu cố định, không kèm dữ liệu nào của người dùng.

        AI nối bằng API key thì model nào cũng có thể được chọn, nên thử luôn việc đọc hạn.
        """
        if self._job is not None:
            return
        self._runners.append(runner := make_runner(self._store))
        provider = chosen_provider(self._store)
        self._reading = self._provider() == "api"
        self._job = Job(0, provider, trial.question() if self._reading else rules(TEST), runner)
        self._job.signals.done.connect(self._on_test_done)
        self._job.signals.failed.connect(self._on_test_failed)
        self._started = time.monotonic()
        self._note = (t("Đang thử..."), "")
        self._pool.start(self._job)
        self.changed.emit()

    def ai_test(self) -> tuple[tuple[str, str], bool]:
        """Câu kết quả và loại của nó, đang thử hay không."""
        return self._note, self._job is not None

    def _on_test_done(self, _id: int, answer: str) -> None:
        seconds = round(time.monotonic() - self._started)
        if self._reading and not trial.passed(answer):
            text = t("AI có trả lời nhưng đọc sai hạn trong thư mẫu. Nên chọn model khác.")
            self._end_test(text, "bad")
            return
        self._end_test(t("Chạy tốt, trả lời sau {n} giây.", n=seconds), "good")

    def _on_test_failed(self, _id: int, error: str) -> None:
        self._end_test(translate(error), "bad")

    def _end_test(self, text: str, tone: str) -> None:
        self._job, self._note = None, (text, tone)
        self.changed.emit()

    # --- dữ liệu ---
    def open_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._store.path.parent)))

    def open_logs(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(errors.log_dir())))

    def weigh(self) -> None:
        if self._weigher is None and not self._over:
            self._weigher = _Weigh()
            self._weigher.signals.done.connect(self._on_weighed)
            self._pool.start(self._weigher)

    def _on_weighed(self, size: int) -> None:
        self._weigher, self._cache = None, size
        if not self._over:  # kết quả có thể về sau khi cửa sổ đã đóng
            self.changed.emit()

    def clear_cache(self) -> None:
        self.clear_requested.emit()
        self.said.emit(t("Đã dọn bộ nhớ đệm."))
        QTimer.singleShot(WEIGH_AGAIN_MS, self, self.weigh)

    def ask_copy(self) -> None:
        start = Path.home() / "Documents" / f"shuukatsu-{datetime.now():%Y%m%d}.db"
        kind = t("Sao lưu (*.db)")
        path, _ = QFileDialog.getSaveFileName(self._window, t("Sao lưu ra file"), str(start), kind)
        if path:
            self.save_copy(Path(path))

    def save_copy(self, path: Path) -> None:
        if path.resolve() == self._store.path.resolve():
            text = t("Đây là file app đang dùng. Chọn chỗ khác.")
            QMessageBox.warning(self._window, t("Sao lưu"), text)
            return
        try:
            backup.copy(self._store.path, path)
        except (OSError, sqlite3.Error) as error:
            text = t("Không ghi được ({error}).", error=type(error).__name__)
            QMessageBox.warning(self._window, t("Sao lưu"), text)
            return
        self.said.emit(t("Đã lưu vào {path}", path=path))

    def ask_restore(self) -> None:
        start, kind = str(backup.folder(self._store.path)), t("Sao lưu (*.db)")
        path, _ = QFileDialog.getOpenFileName(self._window, t("Khôi phục"), start, kind)
        if path:
            self.restore_requested.emit(Path(path))

    def shutdown(self) -> None:
        self._over = True
        for runner in self._runners:
            runner.cancel()
        self._pool.waitForDone(5000)
