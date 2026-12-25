"""Mở app thì ra giao diện nào, bằng ngôn ngữ nào."""

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from shuukatsu import backup, i18n, launch
from shuukatsu.paths import DB_NAME
from shuukatsu.store import Store
from shuukatsu.ui import language

CODE = """
import sys
from types import SimpleNamespace as Fake
import shuukatsu.__main__ as m
import shuukatsu.ui.main_window as old
sys.argv = ["shuukatsu", *sys.argv[1:]]
def window(name):
    def make(_store):
        print(name)
        return Fake(show=lambda: None, crashed=Fake(emit=print))
    return make
old.MainWindow, m.ShellWindow = window("cu"), window("moi")
m.QApplication.exec = lambda *_: 0
sys.exit(m.main())
"""


@pytest.mark.parametrize(("args", "look"), [([], "moi"), (["--moi"], "moi"), (["--cu"], "cu")])
def test_which_look_opens(args, look):
    done = subprocess.run(
        [sys.executable, "-c", CODE, *args], capture_output=True, text=True, timeout=60
    )
    assert (done.returncode, done.stdout.split()) == (0, [look]), done.stderr


@pytest.mark.parametrize(
    ("windows", "name"),
    [
        (["ja-JP", "ja"], "ja"),
        (["en-Latn-US", "en-US", "vi-VN", "ja-JP"], "en"),
        (["vi_VN"], "vi"),
        (["de-DE", "ja-JP"], "ja"),  # thứ tiếng đầu không có thì lấy thứ tiếng kế tiếp
        (["fr-FR"], "en"),
        ([], "en"),
    ],
)
def test_closest_language(windows, name):
    assert i18n.closest(windows) == name


# Chạy main() thật, giả là Windows tiếng Nhật
LANGUAGE = CODE.replace(
    "sys.exit(m.main())",
    """
m.language.QLocale = Fake(
    system=lambda: Fake(uiLanguages=lambda: ["ja-JP"]),
)
m.language.choose = lambda _app, name: print(name)
sys.exit(m.main())
""",
)


def opened(*args) -> list[str]:
    done = subprocess.run(
        [sys.executable, "-c", LANGUAGE, *args], capture_output=True, text=True, timeout=60
    )
    assert done.returncode == 0, done.stderr
    return done.stdout.split()


def test_new_user_gets_the_language_of_windows(data):
    assert opened() == ["ja", "ja", "moi"]  # trước và sau khi mở dữ liệu phải cùng một thứ tiếng
    assert opened() == ["ja", "ja", "moi"]  # lần sau đã có dữ liệu, vẫn giữ
    store = Store(data / DB_NAME)
    store.set_setting("language", "en")
    store.close()
    assert opened() == ["en", "en", "moi"]


def test_old_user_keeps_vietnamese(data):
    data.mkdir()
    Store(data / DB_NAME).close()  # dữ liệu có từ trước, chưa từng chọn ngôn ngữ
    assert opened() == ["vi", "vi", "moi"]


def test_opening_does_not_load_excel_or_the_old_look():
    """Hai thứ này nặng và ít dùng, nạp lúc mở thì app hiện chậm hơn."""
    code = (
        "import sys, shuukatsu.__main__;"
        "print([m for m in ('openpyxl', 'shuukatsu.ui.main_window') if m in sys.modules])"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert done.stdout.strip() == "[]", done.stderr


@pytest.fixture
def vietnamese_after():
    yield
    i18n.choose(i18n.SOURCE)


def save_language(db, name):
    db.parent.mkdir(exist_ok=True)
    store = Store(db)
    store.set_setting(i18n.SETTING, name)
    store.close()


def test_language_before_the_data_is_open(data, monkeypatch):
    db = data / DB_NAME
    windows = SimpleNamespace(system=lambda: SimpleNamespace(uiLanguages=lambda: ["ja-JP"]))
    monkeypatch.setattr(language, "QLocale", windows)
    assert language.before_store(db) == "ja" and not db.exists()  # chỉ đọc, không tạo file
    save_language(db, "")
    assert language.before_store(db) == "vi"  # người đang dùng, chưa từng chọn
    save_language(db, "en")
    backup.make(db)
    db.write_bytes(b"dummy" * 1000)  # file hỏng: lấy ở bản sao lưu
    assert language.before_store(db) == "en"


@pytest.mark.parametrize(("name", "said"), [("en", "already open"), ("ja", "すでに開いて")])
def test_second_window_is_told_in_the_chosen_language(data, name, said):
    save_language(data / DB_NAME, name)
    code = CODE.replace(
        "sys.exit(m.main())",
        """
sys.stdout.reconfigure(encoding="utf-8")
m.QLockFile = lambda _: Fake(tryLock=lambda _: False)
m.QMessageBox = Fake(information=lambda *said: print(said[-1]))
sys.exit(m.main())
""",
    )
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, encoding="utf-8", timeout=60
    )
    assert done.returncode == 1 and said in done.stdout, done.stderr


def test_restore_question_is_translated(monkeypatch, vietnamese_after):
    from shuukatsu import __main__ as main

    said = []
    monkeypatch.setattr(main.QMessageBox, "question", lambda *words: said.append(words[-1]))
    i18n.choose("ja")
    main._ask_restore(Path("shuukatsu-20261225-090500.db"))
    assert "25/12/2026 09:05 のバックアップ" in said[0]


@pytest.mark.parametrize(
    ("name", "text"), [("", "Không mở được app"), ("en", "could not open"), ("ja", "開けません")]
)
def test_broken_install_is_told(data, monkeypatch, vietnamese_after, name, text):
    save_language(data / DB_NAME, name)
    said = []
    monkeypatch.setattr(launch, "tell", said.append)
    monkeypatch.setitem(sys.modules, "shuukatsu.__main__", None)  # import sẽ báo lỗi
    assert launch.run() == 1 and text in said[0]
