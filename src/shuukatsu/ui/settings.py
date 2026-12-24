"""Trang Cài đặt. Đổi gì là lưu ngay, không có nút OK."""

import json
import sqlite3
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QThreadPool, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from .. import ai, backup
from ..prompt import TEST, rules
from ..store import Store
from . import motion, theme
from .ai_job import Job, LoadModels, chosen_provider, closest_model, make_runner
from .export import export_answers


class ModelBox(QComboBox):
    """Chọn model trong danh sách."""

    def __init__(self, models: dict[str, str], current: str):
        super().__init__(maxVisibleItems=24)
        self.setItemDelegate(QStyledItemDelegate(self))  # để theme chỉnh được độ cao dòng
        self.fill(models, current)

    def fill(self, models: dict[str, str], current: str) -> None:
        was_open = self.view().isVisible()
        self.clear()
        for key, label in models.items():
            self.addItem(label, key)
        self.show_model(current)
        if was_open:  # người dùng mở danh sách khi app còn đang hỏi agy
            self.showPopup()

    def show_model(self, model: str) -> None:
        if self.findData(model) < 0:
            self.addItem(model, model)
        self.setCurrentIndex(self.findData(model))


class SettingsPage(QScrollArea):
    restore_requested = Signal(object)  # Path

    def __init__(self, store: Store):
        super().__init__(objectName="settings", widgetResizable=True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._store = store
        self._pool = QThreadPool(self)
        self._job: Job | None = None
        self._loader: LoadModels | None = None
        self._runners: list[ai.Runner] = []
        self._models: dict[str, str] | None = None  # None: chưa lấy

        body = QWidget(objectName="dashboardBody")
        outer = QVBoxLayout(body)
        outer.setContentsMargins(24, 22, 24, 24)
        outer.setSpacing(8)
        outer.addWidget(QLabel("Cài đặt", objectName="headline"))
        self._make_ai(self._section(outer, "AI"))
        self._make_look(self._section(outer, "Giao diện"))
        self._make_data(self._section(outer, "Dữ liệu"))
        outer.addStretch()
        self.setWidget(body)
        motion.SmoothScroll(self)
        motion.ignore_wheel(self.provider, self.gemini, self.claude, self.timeout, self.look)

    @staticmethod
    def _section(outer: QVBoxLayout, title: str) -> QFormLayout:
        outer.addSpacing(14)
        outer.addWidget(QLabel(title, objectName="section"))
        card = QFrame(objectName="answerCard")
        form = QFormLayout(card)
        form.setContentsMargins(16, 14, 16, 14)
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(10)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignVCenter)
        outer.addWidget(card)
        return form

    @staticmethod
    def _buttons(*pairs) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        for text, slot in pairs:
            button = QPushButton(text)
            button.ensurePolished()  # chưa có theme thì hàng này bị tính thấp hơn nút
            button.setMinimumHeight(button.sizeHint().height())
            button.clicked.connect(lambda _=False, slot=slot: slot())
            row.addWidget(button)
        row.addStretch()
        return row

    @staticmethod
    def _hint(text: str = "") -> QLabel:
        label = QLabel(text, objectName="muted", wordWrap=True)
        label.setTextFormat(Qt.TextFormat.PlainText)
        return label

    # --- AI ---
    def _make_ai(self, form: QFormLayout) -> None:
        self.provider = QComboBox()
        for key, label in ai.PROVIDERS.items():
            self.provider.addItem(label, key)
        self.gemini = ModelBox({}, "")
        self.claude = ModelBox(ai.CLAUDE_MODELS, "")
        self.timeout = QSpinBox(minimum=60, maximum=900, singleStep=30, suffix=" giây")
        self.timeout.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.test_button = QPushButton("Thử AI")
        self.test_button.clicked.connect(lambda _=False: self._test())
        self.ai_note = self._hint()
        self.provider.activated.connect(lambda _index: self._save_provider())
        for box, key in ((self.gemini, "gemini_model"), (self.claude, "claude_model")):
            box.activated.connect(lambda _index, b=box, k=key: self._save_model(b, k))
        self.timeout.valueChanged.connect(
            lambda value: self._store.set_setting("ai_timeout", str(value))
        )
        for widget in (self.provider, self.gemini, self.claude, self.timeout):
            widget.installEventFilter(self)  # lăn chuột để cuộn trang không được làm đổi cài đặt
        form.addRow("Dùng AI", self.provider)
        form.addRow("Model", self.gemini)
        form.addRow("Model", self.claude)
        form.addRow("Chờ tối đa", self.timeout)
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(self.test_button, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(self.ai_note, 1)
        form.addRow(row)
        self._ai_form = form

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.Wheel:
            event.ignore()
            return True
        return super().eventFilter(watched, event)

    def _save_provider(self) -> None:
        self._store.set_setting("ai_provider", self.provider.currentData())
        self.ai_note.setText("")
        self._show_provider()

    def _show_provider(self) -> None:
        chosen = self.provider.currentData()
        self._ai_form.setRowVisible(self.gemini, chosen == "gemini")
        self._ai_form.setRowVisible(self.claude, chosen == "claude")
        if chosen == "gemini":
            self._load_models()
        elif chosen in ("codex", "api"):
            self.ai_note.setText("Model và API key của AI này chọn ở giao diện mới.")

    def _save_model(self, box: ModelBox, key: str) -> None:
        self._store.set_setting(key, box.currentData())
        self.ai_note.setText("")

    def _gemini_model(self) -> str:
        return self._store.get_setting("gemini_model") or ai.DEFAULT_GEMINI_MODEL

    def _load_models(self) -> None:
        if self._models is not None or self._loader is not None:
            return
        self._runners.append(runner := ai.Runner(60))
        self._loader = LoadModels(runner)
        self._loader.signals.done.connect(self._on_models)
        self._pool.start(self._loader)

    def _on_models(self, models: dict[str, str] | None) -> None:
        self._loader = None
        if models is None:
            self.ai_note.setText(
                "Không lấy được danh sách model từ agy. Mở lại trang Cài đặt để thử lần nữa."
            )
            return
        self._models = models
        self._store.set_setting("gemini_models", json.dumps(models))
        if (old := self._gemini_model()) not in models:  # agy đổi tên hoặc bỏ model
            new = closest_model(old, models)
            self._store.set_setting("gemini_model", new)
            self.ai_note.setText(f"agy không có model {old} nên app đổi sang {models[new]}.")
        self.gemini.fill(models, self._gemini_model())

    def _known_models(self) -> dict[str, str]:
        """Danh sách của lần trước, để có ngay cái mà chọn trong lúc hỏi lại agy."""
        saved = json.loads(self._store.get_setting("gemini_models") or "{}")
        return self._models or saved or {ai.DEFAULT_GEMINI_MODEL: "Gemini Hydrogen (Medium)"}

    def _test(self) -> None:
        """Gửi một câu cố định, không kèm dữ liệu nào của người dùng."""
        if self._job is not None:
            return
        self._runners.append(runner := make_runner(self._store))
        provider = chosen_provider(self._store)
        self._job = Job(0, provider, rules(TEST), runner)
        self._job.signals.done.connect(self._on_test_done)
        self._job.signals.failed.connect(self._on_test_failed)
        self._started = time.monotonic()
        self.test_button.setEnabled(False)
        theme.set_tone(self.ai_note, "")
        self.ai_note.setText("Đang thử...")
        self._pool.start(self._job)

    def _on_test_done(self, _id: int, _text: str) -> None:
        self._end_test(
            f"Chạy tốt, trả lời sau {time.monotonic() - self._started:.0f} giây.", "good"
        )

    def _on_test_failed(self, _id: int, error: str) -> None:
        self._end_test(error, "danger")

    def _end_test(self, text: str, tone: str) -> None:
        self._job = None
        self.test_button.setEnabled(True)
        self.ai_note.setText(text)
        theme.set_tone(self.ai_note, tone)

    # --- giao diện ---
    def _make_look(self, form: QFormLayout) -> None:
        self.look = QComboBox()
        for key, label in theme.CHOICES.items():
            self.look.addItem(label, key)
        self.look.activated.connect(lambda _index: self._save_look())
        self.look.installEventFilter(self)
        form.addRow("Màu", self.look)

    def _save_look(self) -> None:
        self._store.set_setting("theme", self.look.currentData())
        theme.choose(QApplication.instance(), self.look.currentData())

    # --- dữ liệu ---
    def _make_data(self, form: QFormLayout) -> None:
        self.place = theme.ElidedLabel(name="muted")  # đường dẫn dài không được đẩy rộng trang
        self.backups = self._hint()
        form.addRow("Nơi lưu", self.place)
        form.addRow("Sao lưu", self.backups)
        form.addRow(
            self._buttons(
                ("Mở thư mục", self._open_folder),
                ("Sao lưu ra file", self._save_copy),
                ("Khôi phục", self._restore),
            )
        )
        form.addRow(self._buttons(("Xuất Kho ES ra file chữ", self._export_answers)))
        form.addRow(
            self._hint(
                "Bản sao lưu gồm danh sách công ty, tóm tắt, sự kiện, Kho ES và cài đặt. "
                "Không có mật khẩu và phiên đăng nhập."
            )
        )

    def _open_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._store.path.parent)))

    def _export_answers(self) -> None:
        export_answers(self, self._store)

    def _save_copy(self) -> None:
        start = Path.home() / "Documents" / f"shuukatsu-{datetime.now():%Y%m%d}.db"
        path, _ = QFileDialog.getSaveFileName(self, "Sao lưu ra file", str(start), "Sao lưu (*.db)")
        if path:
            self.save_copy(Path(path))

    def save_copy(self, path: Path) -> None:
        if path.resolve() == self._store.path.resolve():
            QMessageBox.warning(self, "Sao lưu", "Đây là file app đang dùng. Chọn chỗ khác.")
            return
        try:
            backup.copy(self._store.path, path)
        except (OSError, sqlite3.Error) as error:
            QMessageBox.warning(self, "Sao lưu", f"Không ghi được ({type(error).__name__}).")
            return
        self.backups.setText(f"Đã lưu vào {path}")

    def _restore(self) -> None:
        start = backup.folder(self._store.path)
        path, _ = QFileDialog.getOpenFileName(self, "Khôi phục", str(start), "Sao lưu (*.db)")
        if path:
            self.restore_requested.emit(Path(path))

    # --- hiện ---
    def refresh(self) -> None:
        get = self._store.get_setting
        self.provider.setCurrentIndex(
            max(0, self.provider.findData(get("ai_provider", ai.DEFAULT_PROVIDER)))
        )
        self.gemini.fill(self._known_models(), self._gemini_model())
        self.claude.show_model(get("claude_model"))
        self.timeout.blockSignals(True)
        self.timeout.setValue(int(get("ai_timeout", str(ai.TIMEOUT))))
        self.timeout.blockSignals(False)
        self.look.setCurrentIndex(max(0, self.look.findData(get("theme"))))
        self.place.setText(str(self._store.path.parent))
        copies = backup.existing(self._store.path)
        self.backups.setText(
            f"Tự động mỗi ngày một bản, giữ {backup.KEEP} bản. "
            + (f"Bản mới nhất: {backup.when(copies[0])}." if copies else "Chưa có bản nào.")
        )
        self._show_provider()

    def shutdown(self) -> None:
        for runner in self._runners:
            runner.cancel()
        self._pool.waitForDone(5000)
