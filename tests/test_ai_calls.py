"""Quanh lần gọi AI: chữ gửi đi, đọc kết quả, thử lại, dọn hội thoại của agy."""

import sys
from datetime import date
from pathlib import Path

import pytest
from conftest import SITE
from test_update_browser import add, update_all  # noqa: F401

from shuukatsu import ai, digest
from shuukatsu.ai import Page
from shuukatsu.labels import is_holiday
from shuukatsu.mailbox import Mail, mail_page
from shuukatsu.ui import ai_job, updater

GOOD = '{"tin_moi": [], "su_kien": []}'
MENU = "トップ\n2028卒 新卒採用\nログアウト"


# --- chữ của thư ---
def _mail(body: str) -> list[str]:
    title = "冬インターンのご案内"
    listing = Page("", "", f"{MENU}\n受信箱\n2026/12/11\n{title}\n本社ビル\n↑トップへ")
    page = Page("", "", f"{MENU}\n{title}\n差出人：採用担当\n{body}\n↑トップへ")
    return mail_page(Mail(title, "2026/12/11"), page, listing).text.splitlines()


def test_repeated_lines_of_a_mail_are_kept():
    body = [
        "■ A",
        "日程:2月22日",
        "場所:本社ビル",
        "■ B",
        "日程:2月22日",
        "場所:本社ビル",
        "以上",
    ]
    lines = _mail("\n".join(body))
    assert lines[-len(body) :] == body
    assert "トップ" not in lines and "ログアウト" not in lines and "↑トップへ" not in lines


def test_line_of_a_mail_that_the_list_also_has_is_kept():
    assert _mail("場所は\n本社ビル\nです")[-3:] == ["場所は", "本社ビル", "です"]


@pytest.mark.parametrize(
    "line", ["締切まで残り10日です(1月4日 15:00)", "あと3日!ES締切は12月28日", "12:00 現在の締切"]
)
def test_countdown_lines_of_a_mail_are_kept(line):
    assert line in _mail(f"{line}\n以上")


# --- đọc kết quả ---
@pytest.mark.parametrize(
    ("kind", "given", "kept"),
    [
        ("deadline", "24:00", "23:59"),
        ("deadline", "２４：００", "23:59"),
        ("deadline", "17:00頃", "17:00"),
        ("deadline", "9:00", "09:00"),
        ("deadline", "10:00~17:00", "17:00"),
        ("event", "13:00~14:00", "13:00"),
        ("deadline", "25:00", ""),
        ("deadline", "午後", ""),
        ("deadline", "", ""),
    ],
)
def test_odd_time_does_not_lose_the_event(kind, given, kept):
    item = {"loai": kind, "ngay": "2099-01-20", "gio": given, "viec": "Nộp ES", "goc": "ES締切"}
    checked = digest.check({"su_kien": [item]}, {}, date(2026, 12, 25))
    assert [(e.day, e.time) for e in digest.events_of(checked)] == [("2099-01-20", kept)]


def test_work_during_a_holiday_is_kept():
    assert not is_holiday("冬期休暇を利用したインターンシップ", "Intern kỳ nghỉ đông")
    assert not is_holiday("年末年始休業のため締切は12月25日", "")
    assert is_holiday("年末年始休業のお知らせ", "")


# --- thử lại ---
class FakeAI:
    label = "AI giả"

    def __init__(self, *answers):
        self.answers, self.asked = list(answers), 0

    def ask(self, _prompt, _runner):
        self.asked += 1
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(ai, "RETRY_AFTER", 0)


def test_broken_command_is_tried_once_more():
    fake = FakeAI(ai.Flaky("mã 3"), "OK")
    assert ai.ask(fake, "x", ai.Runner()) == "OK" and fake.asked == 2
    fake = FakeAI(ai.Flaky("mã 3"), ai.Flaky("mã 3"), "OK")
    with pytest.raises(ai.AIError):
        ai.ask(fake, "x", ai.Runner())
    assert fake.asked == 2


def test_timeout_and_quota_are_not_tried_again(tmp_path):
    fake = FakeAI(ai.AIError("AI không trả lời sau 180 giây."), "OK")
    with pytest.raises(ai.AIError):
        ai.ask(fake, "x", ai.Runner())
    assert fake.asked == 1
    for text, kind in (("building toolbox: bad schema", ai.Flaky), ("quota exceeded", ai.AIError)):
        script = f"import sys; sys.stderr.write({text!r}); sys.exit(3)"
        with pytest.raises(ai.AIError) as caught:
            ai.Runner().run([sys.executable, "-c", script], "", str(tmp_path))
        assert type(caught.value) is kind


def readable(raw: str) -> bool:
    return digest.read_summary(raw) is not None


def test_answer_without_dates_is_asked_again():
    for answers, kept in (
        (("không có JSON", GOOD), GOOD),
        (("hỏng 1", "hỏng 2"), "hỏng 2"),
        (("hỏng 1", ai.Flaky("mã 3")), "hỏng 1"),
    ):
        fake = FakeAI(*answers)
        assert ai.ask(fake, "x", ai.Runner(), readable) == kept and fake.asked == 2


def test_cancelled_while_asking_again():
    runner = ai.Runner()
    fake = FakeAI("hỏng", ai.AIError("Đã hủy."))
    runner.cancel()
    with pytest.raises(ai.AIError, match="hủy"):
        ai.ask(fake, "x", runner, readable)


def test_page_is_read_again_if_ai_gives_no_dates(window, store, site, wait, add, monkeypatch):  # noqa: F811
    fake = FakeAI("hỏng 1", "hỏng 2", GOOD)
    monkeypatch.setattr(updater, "STUCK_AFTER", 1)
    monkeypatch.setattr(ai_job, "make_provider", lambda *_: fake)
    account = add("dummy", f"{SITE}/basic")
    store.update(account, status_ri="Đang nhận ES")
    assert "không trả về danh sách ngày" in update_all(window, store, wait)["dummy"][0]
    assert store.summarized_mark(account) == ""
    assert store.account(account).status_ri == "Đang nhận ES"  # không xóa điều đã biết
    update_all(window, store, wait)
    assert fake.asked == 3 and store.summarized_mark(account)
    update_all(window, store, wait)
    assert fake.asked == 3


# --- cấu hình riêng cho agy ---
@pytest.mark.parametrize("failure", [None, ai.AIError("quá giờ"), "không phải JSON"])
def test_agy_runs_in_its_own_folder_and_leaves_nothing(monkeypatch, failure):
    monkeypatch.setattr(ai.shutil, "which", lambda name: name)
    used = []

    class FakeRunner:
        def run(self, command, _prompt, cwd):
            (home,) = [
                part.split("=", 1)[1] for part in command if part.startswith("--gemini_dir=")
            ]
            assert not Path(home).exists()  # mới tinh: không có MCP, plugin hay hội thoại nào
            assert not Path(home).is_relative_to(Path.home() / ".gemini")
            assert not Path(cwd).is_relative_to(home) and not list(Path(cwd).iterdir())
            settings = Path(command[command.index("--settings") + 1]).read_text(encoding="utf-8")
            assert "mcp(*)" in settings  # vẫn cấm công cụ như trước
            Path(home, "conversations").mkdir(parents=True)
            Path(home, "conversations", "dummy.db").write_text("trang", encoding="utf-8")
            used.append(Path(home))
            if isinstance(failure, Exception):
                raise failure
            return failure or '{"status": "SUCCESS", "response": " chào "}'

    if failure is None:
        assert ai.Gemini("dummy").ask("x", FakeRunner()) == "chào"
    else:
        with pytest.raises(ai.AIError):
            ai.Gemini("dummy").ask("x", FakeRunner())
    assert len(used) == 1 and not used[0].parent.exists()


def test_agy_without_the_folder_flag_is_not_used_with_personal_settings(tmp_path):
    script = (
        "import sys; sys.stderr.write('flags provided but not defined: -gemini_dir'); sys.exit(2)"
    )
    with pytest.raises(ai.AIError, match="chọn Claude") as caught:
        ai.Runner().run([sys.executable, "-c", script], "", str(tmp_path))
    assert type(caught.value) is ai.AIError  # hỏi lại cũng vậy, nên không thử lần hai


def test_agy_does_not_update_itself_when_the_app_calls_it(tmp_path):
    script = "import os; print(os.environ['AGY_CLI_DISABLE_AUTO_UPDATE'], bool(os.environ['PATH']))"
    assert ai.Runner().run([sys.executable, "-c", script], "", str(tmp_path)) == "1 True"
