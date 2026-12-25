"""Vỏ HTML không được chạy mã nằm trong tên công ty, thư, câu trả lời AI. Lớp này đang đứng vững."""

import json

import pytest

EVIL = (
    '<img src=x onerror="window.pwned=1"><script>window.pwned=1</script>'
    '"><svg onload="window.pwned=1">'
)
MARKDOWN = (
    f"{EVIL}\n\n[bấm](javascript:window.pwned=1) **{EVIL}** `{EVIL}`\n\n"
    f"| a | b |\n|---|---|\n| {EVIL} | x |\n\n- {EVIL}"
)
LOOK = """JSON.stringify([typeof window.pwned,
  document.querySelectorAll('img, svg, iframe, a[href], body script, [onerror], [onload]').length,
  document.body.innerText.includes('onerror')])"""


@pytest.fixture
def shell(qapp, store, site, settle):
    from shuukatsu.store import Event
    from shuukatsu.ui.shell_window import ShellWindow

    account_id = store.add(f"株式会社{EVIL}", "https://mypage.example.jp/home", "dummy-id")
    store.update(account_id, note=EVIL, status_bun=EVIL)
    store.add_events(account_id, [Event("deadline", "2099-01-01", "10:00", EVIL, EVIL)])
    store.add_summary(account_id, EVIL, "x", MARKDOWN)
    store.save_folder(None, EVIL, {account_id})
    chat = store.add_chat(account_id, EVIL)
    store.add_chat_message(chat, "ai", MARKDOWN, EVIL)
    store.add_chat_message(chat, "user", EVIL, EVIL)
    store.save_answer(None, account_id, EVIL, EVIL, 100)
    window = ShellWindow(store)
    window.show()
    settle(1.5)
    window.sample = account_id
    yield window
    window.close()


def test_text_never_becomes_code(shell, wait, settle):
    seen = False
    for place in ("home", "company", "dashboard", "answers", "register", "settings"):
        if place == "company":
            shell.show_company(shell.sample)
        else:
            shell.show_page(place)
        settle(0.6)
        got = []
        shell.shell.page().runJavaScript(LOOK, 0, got.append)
        wait(lambda got=got: got)
        ran, tags, as_text = json.loads(got[0])
        assert (ran, tags) == ("undefined", 0), place
        seen = seen or as_text
    assert seen, "chữ độc phải hiện ra dưới dạng chữ, nếu không thì test này không thử gì"


def test_shell_cannot_leave_or_load_from_outside(shell, wait, settle):
    code = """(() => { let error = '';
      try { eval('window.pwned=3') } catch (e) { error = e.name }
      fetch('https://mypage.example.jp/x').catch((e) => { window.failed = e.name });
      location.href = 'https://mypage.example.jp/home'; return error })()"""
    got = []
    shell.shell.page().runJavaScript(code, 0, got.append)
    settle(1)
    shell.shell.page().runJavaScript("window.failed", 0, got.append)
    wait(lambda: len(got) == 2)
    assert got == ["EvalError", "TypeError"]
    assert shell.shell.url().fileName() == "index.html"
