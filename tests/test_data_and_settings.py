"""Chỗ để dữ liệu, sao lưu, khôi phục, báo lỗi, trang Cài đặt."""

import os
import sqlite3
import subprocess
import sys
import threading
from datetime import datetime, timedelta

import pytest
from conftest import LOGIN_ID, SECRET, SITE
from PySide6.QtWidgets import QPushButton

from shuukatsu import ai, backup, diagnostics, errors, moving, paths, vault
from shuukatsu.__main__ import open_store
from shuukatsu.store import Store
from shuukatsu.ui import ai_job, export, settings, theme


# --- chỗ để dữ liệu ---
@pytest.fixture
def places(tmp_path, monkeypatch):
    monkeypatch.delenv("SHUUKATSU_DATA")
    old, new = tmp_path / "code" / "data", tmp_path / "home" / ".shuukatsu"
    new.parent.mkdir()
    monkeypatch.setattr(paths, "_old", lambda: old)
    monkeypatch.setattr(paths, "_new", lambda: new)
    return old, new


def _old_data(old):
    (old / "profiles" / "1").mkdir(parents=True)
    (old / "profiles" / "1" / "Cookies").write_text("dummy", encoding="utf-8")
    store = Store(old / paths.DB_NAME)
    store.add("dummy")
    return store


def test_old_data_is_moved_whole(places):
    old, new = places
    _old_data(old).close()
    assert paths.data_dir() == old
    paths.move_old_data()
    assert paths.data_dir() == new and not old.exists()
    assert (new / "profiles" / "1" / "Cookies").exists()
    store = Store(new / paths.DB_NAME)
    assert [a.name for a in store.accounts()] == ["dummy"]
    store.close()
    paths.move_old_data()  # lần mở sau không làm gì
    assert paths.data_dir() == new


def test_moved_data_is_only_for_this_user(places):
    """Đổi tên thì Windows giữ quyền của chỗ cũ, nơi mọi tài khoản trên máy đều đọc được."""

    def everyone_reads(path):
        done = subprocess.run(
            ["icacls", str(path), "/findsid", "*S-1-5-32-545"], capture_output=True
        )
        return str(path).encode() in done.stdout

    old, new = places
    _old_data(old).close()
    allow = ["icacls", str(old), "/grant", "*S-1-5-32-545:(OI)(CI)(RX)"]
    subprocess.run(allow, capture_output=True, check=True)
    assert everyone_reads(old / paths.DB_NAME)
    paths.move_old_data()
    for path in (new, new / paths.DB_NAME, new / "profiles" / "1" / "Cookies"):
        assert path.exists() and not everyone_reads(path)


def test_data_in_use_is_left_alone(places):
    """App bản cũ còn đang mở."""
    old, new = places
    store = _old_data(old)
    new.mkdir()
    paths.move_old_data()
    assert paths.data_dir() == old and len(store.accounts()) == 1
    store.close()


def test_new_install_uses_home(places):
    paths.move_old_data()
    assert paths.data_dir() == places[1]


# --- sao lưu ---
def test_one_backup_a_day_and_old_ones_go(tmp_path):
    db = tmp_path / "a.db"
    Store(db).close()
    other = backup.folder(db) / "cua-toi.db"
    other.parent.mkdir()
    other.write_text("dummy", encoding="utf-8")
    day = datetime(2026, 12, 1, 9)
    for i in range(backup.KEEP + 3):
        assert backup.daily(db, day + timedelta(days=i))
        assert backup.daily(db, day + timedelta(days=i, hours=2)) is None
    copies = backup.existing(db)
    assert len(copies) == backup.KEEP and other.exists()
    assert backup.when(copies[0]) == "17/12/2026 09:00" and backup.is_good(copies[0])


def test_backup_is_not_replaced_by_a_failed_copy(tmp_path):
    good = tmp_path / "good.db"
    Store(good).close()
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"dummy" * 500)
    with pytest.raises(sqlite3.DatabaseError):
        backup.copy(bad, good)
    assert backup.is_good(good) and not backup.is_good(bad)
    assert not backup.is_good(tmp_path / "missing.db")
    assert not list(tmp_path.glob("*.tmp"))


def test_damaged_data_is_restored_on_start(tmp_path):
    db = tmp_path / paths.DB_NAME
    store = open_store(db, ask=None)
    store.add("dummy")
    store.close()
    open_store(db, ask=None).close()
    assert len(backup.existing(db)) == 1
    db.write_bytes(b"dummy" * 500)
    with pytest.raises(sqlite3.DatabaseError):
        open_store(db, ask=lambda _copy: False)
    store = open_store(db, ask=lambda _copy: True)
    assert [a.name for a in store.accounts()] == ["dummy"]
    assert len(list(tmp_path.glob("hong-*.db"))) == 1
    store.close()


def test_restore_keeps_login_safety(window, store, open_site, wait, tmp_path):
    moving.settle(store)  # app làm việc này lúc mở: ghi dấu máy vào dữ liệu
    session = open_site(f"{SITE}/basic")
    first = session.account_id
    wait(session.at_top)
    copy = tmp_path / "copy.db"
    window.settings.save_copy(copy)
    store.update(first, login_fails=2)
    later = store.add("dummy sau", f"{SITE}/basic", LOGIN_ID)
    vault.set_password(later, SECRET)
    store.set_setting("theme", "light")

    window.restore(copy)
    assert [a.id for a in store.accounts()] == [first]
    assert store.account(first).login_fails == 2  # bản cũ ghi 0, không được thử thêm 2 lần nữa
    assert window._sessions == {} and window.stack.currentWidget() is window.dashboard
    # Công ty thêm sau khi khôi phục không được nhận mật khẩu của công ty đã biến mất
    fresh = store.add("dummy mới")
    assert fresh > later and vault.get_password(fresh) is None
    # Quay lại được dữ liệu ngay trước khi khôi phục
    window.restore(backup.existing(store.path)[0])
    assert {a.id for a in store.accounts()} == {first, later}


def test_restored_account_keeps_its_profile(store, tmp_path):
    account = store.add("dummy")
    gone = store.add("dummy cũ")
    copy = tmp_path / "copy.db"
    backup.copy(store.path, copy)
    store.delete(account)
    store.set_setting("profiles_to_delete", f"{account} 77")
    store.restore_from(copy)
    assert store.get_setting("profiles_to_delete") == "77"
    assert {a.id for a in store.accounts()} == {account, gone}


# --- báo lỗi ---
@pytest.fixture
def crash_notice(window, monkeypatch):
    monkeypatch.setattr(sys, "excepthook", errors.hook)
    monkeypatch.setattr(errors, "listener", window.crashed.emit)
    diagnostics.turn(True)
    return window.crash_banner


def test_error_in_a_button_is_shown(window, crash_notice, wait, data):
    def broken():
        raise KeyError(SECRET)

    button = QPushButton()
    button.clicked.connect(broken)
    button.click()
    button.click()
    wait(lambda: not crash_notice.isHidden())
    assert "KeyError" in crash_notice.label.text() and SECRET not in crash_notice.label.text()
    log = (data / "logs" / "events.jsonl").read_text(encoding="utf-8")
    assert log.count("KeyError") == 1 and SECRET not in log


def test_error_in_another_thread_is_shown(crash_notice, wait):
    def broken():
        try:
            raise ValueError("dummy")
        except ValueError as error:
            errors.hook(type(error), error, error.__traceback__)

    threading.Thread(target=broken).start()
    wait(lambda: "ValueError" in crash_notice.label.text())


# --- cài đặt ---
MODELS = {"gemini-4-hydrogen-medium": "Hydrogen (Medium)", "gemini-4-neon-high": "Neon (High)"}


@pytest.fixture
def page(window, monkeypatch, wait):
    monkeypatch.setattr(ai, "gemini_models", lambda _runner: MODELS)
    window.show_page("settings")
    wait(lambda: window.settings._models)
    return window.settings


def test_settings_page_in_sidebar(window, page):
    assert window.stack.currentWidget() is page
    assert window.sidebar.pages["settings"].isChecked()


def test_choose_model(page, store):
    assert page.gemini.currentText() == "Hydrogen (Medium)"
    page.gemini.setCurrentIndex(1)
    page.gemini.activated.emit(1)
    assert ai_job.chosen_provider(store).model == "gemini-4-neon-high"

    page.provider.setCurrentIndex(page.provider.findData("claude"))
    page.provider.activated.emit(1)
    assert page.gemini.isHidden() and not page.claude.isHidden()
    page.claude.setCurrentIndex(page.claude.findData("sonnet"))
    page.claude.activated.emit(0)
    provider = ai_job.chosen_provider(store)
    assert isinstance(provider, ai.Claude) and provider.model == "sonnet"
    page.timeout.setValue(300)
    assert ai_job.make_runner(store)._timeout == 300
    page.refresh()
    assert page.claude.currentText() == "Sonnet" and page.timeout.value() == 300


def test_list_opened_too_early_is_completed(window, store, monkeypatch, wait):
    """Bấm vào ô khi agy chưa trả lời thì danh sách vẫn phải đầy đủ sau đó."""
    ready = threading.Event()
    monkeypatch.setattr(ai, "gemini_models", lambda _runner: ready.wait(5) and MODELS)
    window.show_page("settings")
    box = window.settings.gemini
    box.setFocus()
    box.showPopup()
    assert box.count() == 1
    ready.set()
    wait(lambda: box.count() == 2)
    assert box.view().isVisible()
    box.hidePopup()
    window.settings._models = None  # lần mở app sau: có ngay danh sách cũ
    window.settings.refresh()
    assert box.count() == 2


def test_unknown_model_is_replaced(window, store, monkeypatch, wait):
    store.set_setting("gemini_model", "gemini-4-neon-hihg")
    monkeypatch.setattr(ai, "gemini_models", lambda _runner: MODELS)
    window.show_page("settings")
    wait(lambda: window.settings._models)
    assert store.get_setting("gemini_model") == "gemini-4-neon-high"
    assert "Neon (High)" in window.settings.ai_note.text()


def test_try_ai_sends_nothing_personal(page, wait, monkeypatch):
    prompts = []

    class FakeAI:
        def ask(self, prompt, _runner):
            prompts.append(prompt)
            if len(prompts) > 1:
                raise ai.AIError("Hết lượt dùng.")
            return "OK"

    monkeypatch.setattr(settings, "chosen_provider", lambda _store: FakeAI())
    page._test()
    wait(lambda: "Chạy tốt" in page.ai_note.text())
    assert prompts == ["Trả lời đúng một chữ: OK"]
    page._test()
    wait(lambda: "Hết lượt" in page.ai_note.text())
    assert page.test_button.isEnabled()


def test_model_goes_into_the_command():
    class FakeRunner:
        def run(self, command, _prompt, _cwd):
            self.command = command
            return "ok"

    runner = FakeRunner()
    try:
        ai.Claude("sonnet").ask("x", runner)
    except ai.AIError:
        pytest.skip("máy không có claude")
    assert runner.command[-2:] == ["--model", "sonnet"]


def test_gemini_model_list(monkeypatch):
    class FakeRunner:
        def run(self, *_args):
            return "Fetching...\ngemini-a\tGemini A (Low)\n--bad\tX\nrubbish line"

    monkeypatch.setattr(ai, "_program", lambda name: name)
    assert ai.gemini_models(FakeRunner()) == {"gemini-a": "Gemini A (Low)"}


def test_runner_timeout():
    command = [sys.executable, "-c", "import time; time.sleep(30)"]
    with pytest.raises(ai.AIError, match="sau 1 giây"):
        ai.Runner(1).run(command, "", ".")


def test_theme_choice(page, store, qapp):
    try:
        for choice, base in (("light", theme.LIGHT["base"]), ("dark", theme.DARK["base"])):
            page.look.setCurrentIndex(page.look.findData(choice))
            page.look.activated.emit(0)
            assert store.get_setting("theme") == choice and theme.color("base") == base
    finally:
        theme.choose(qapp, "")


def test_answers_as_text(store):
    account = store.add("dummy điện tử")
    store.save_answer(None, account, "志望動機", "dummy A", 400)
    store.save_answer(None, None, "ガクチカ", "dummy B", 0)
    text = export.answers_text(store.answers(), {account: "dummy điện tử"})
    assert text.index("# Dùng chung") < text.index("dummy B") < text.index("# dummy điện tử")
    assert text.index("## 志望動機") < text.index("dummy A")


def test_importing_the_app_does_not_move_data(tmp_path):
    """shuukatsu.bat thử import trước khi mở. Việc đó không được đụng tới dữ liệu."""
    code = "import shuukatsu.__main__ as m, shuukatsu.paths as p; print(callable(m.main))"
    env_home = {**os.environ, "USERPROFILE": str(tmp_path)}
    env_home.pop("SHUUKATSU_DATA")
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, env=env_home, check=True
    )
    assert done.stdout.strip() == "True" and not (tmp_path / ".shuukatsu").exists()
