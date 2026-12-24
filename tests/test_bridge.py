"""Vỏ HTML và cầu QWebChannel: chỉ việc có tên mới chạy, và không gì bí mật đi sang vỏ."""

import itertools
import json
import re
import sqlite3
import sys
import threading
import time
import traceback
from datetime import date, datetime, timedelta

import pytest
import test_theme
from conftest import LOGIN_ID, SECRET, SITE
from PySide6.QtCore import QEvent, QObject, QUrl
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWidgets import QApplication, QMessageBox
from test_update_browser import add, fake_ai  # noqa: F401 (fixture)

from shuukatsu import ai, backup, i18n, person, trial, vault
from shuukatsu.store import EVERYONE, Event, Store
from shuukatsu.ui import ai_job, language, preferences, shell_palette, theme
from shuukatsu.ui.ai_job import Job
from shuukatsu.ui.bridge import ACTIONS, Bridge
from shuukatsu.ui.shell_view import INDEX
from shuukatsu.ui.updater import Outcome

NAME = "株式会社サンプル"
SOON = f"{datetime.now() + timedelta(days=2):%Y-%m-%d}"
LATER = f"{datetime.now() + timedelta(days=20):%Y-%m-%d}"


@pytest.fixture
def shell(qapp, store, site, wait, monkeypatch):
    """Cửa sổ với vỏ mới. `make()` sau khi đã thêm công ty vào store."""
    from shuukatsu.ui.shell_window import ShellWindow

    made, broken = [], []
    # Lỗi Python trong một nút bấm không tự làm test hỏng, nên phải hứng lấy
    monkeypatch.setattr(
        sys, "excepthook", lambda *error: broken.append("".join(traceback.format_exception(*error)))
    )

    def wait(condition, timeout=20.0, what="điều kiện", wait=wait):
        wait(condition, timeout, what)  # máy bận thì mở một trang web mất nhiều giây

    def make():
        window = ShellWindow(store)
        made.append(window)
        window.payloads = []
        window.bridge.pushed.connect(lambda name, raw: window.payloads.append((name, raw)))
        window.show()
        window.resize(1360, 860)  # sau show(), vì lúc hiện app thu cho vừa màn hình ảo 800x800

        def js(code):
            box = []
            window.shell.page().runJavaScript(code, 0, box.append)
            wait(lambda: box, what=code)
            return box[0]

        def see(code, what=""):
            wait(lambda: js(code), what=what or code)

        def click(selector):
            see(f"!!document.querySelector({json.dumps(selector)})")
            js(f"document.querySelector({json.dumps(selector)}).click()")

        window.js, window.see, window.click, window.wait = js, see, click, wait
        see("typeof store === 'object' && !!document.querySelector('.nav') && shown === 'home'")
        return window

    yield make
    assert broken == []
    for window in filter(ShellWindow.isVisible, made):  # test có thể đã tự đóng
        assert window.shell.page().complaints == []  # không có lỗi JavaScript nào
        window.close()
    theme.choose(qapp, "")
    language.reset(qapp)
    for _ in range(20):
        qapp.processEvents()


# --- cầu ---
@pytest.mark.parametrize(
    ("name", "raw"),
    [
        ("deleteAll", "[]"),  # không có trong danh sách
        ("__init__", "[]"),
        ("open", "[]"),  # thiếu tham số
        ("open", '["1"]'),  # sai kiểu
        ("open", "[true]"),  # True cũng là int trong Python
        ("open", "[1, 2]"),
        ("open", '{"id": 1}'),
        ("open", "không phải JSON"),
        ("chat", "[1]"),
        ("ask", '["hỏi", "có"]'),
    ],
)
def test_bridge_ignores_what_it_does_not_know(qapp, settle, name, raw):
    bridge, asked = Bridge(), []
    bridge.asked.connect(lambda *args: asked.append(args))
    bridge.call(name, raw)
    settle(0.05)
    assert asked == []


def test_bridge_answers_the_page_before_acting(qapp, wait):
    bridge, asked = Bridge(), []
    bridge.asked.connect(lambda *args: asked.append(args))
    bridge.call("event", '[3, "done"]')
    assert asked == []  # việc mở hộp thoại không được giữ trang đứng chờ
    wait(lambda: asked)
    assert asked == [("event", [3, "done"])]


def test_bridge_sends_only_changes_and_repeats_after_reload(qapp):
    bridge, sent = Bridge(), []
    bridge.pushed.connect(lambda name, raw: sent.append((name, json.loads(raw))))
    bridge.push("list", {"tên": "あ"})
    bridge.push("list", {"tên": "あ"})
    bridge.send("toast", {"text": "xong"})
    assert sent == [("list", {"tên": "あ"}), ("toast", {"text": "xong"})]
    sent.clear()
    bridge.repeat()
    assert sent == [("list", {"tên": "あ"})]  # thông báo cũ không hiện lại


def test_every_button_in_the_shell_has_an_action(shell):
    code = "".join(p.read_text(encoding="utf-8") for p in INDEX.parent.glob("*.js"))
    assert set(re.findall(r'\bcall\("(\w+)"', code)) == ACTIONS.keys()
    assert shell()._actions.keys() == ACTIONS.keys()


def test_nothing_secret_reaches_the_shell(shell, store, add):  # noqa: F811
    first = add(NAME, f"{SITE}/basic?code=dummy-private", note="ghi chú")
    add("架空", f"{SITE}/captcha?code=dummy-private", login_fails=2)
    window = shell()
    window.click(f'[data-key="company-{first}"]')
    window.see("shown === 'company'")
    window.click('[data-key="open"]')
    window.wait(lambda: window._opened and window._current.at_top(), what="đăng nhập xong")
    window.see("shown === 'web' && store.web.opened")
    window.show_page("settings")
    sent = json.dumps(window.payloads, ensure_ascii=False) + window.js("document.body.innerText")
    assert {name for name, _ in window.payloads} >= {"list", "home", "company", "web", "chat"}
    leaked = [
        name
        for name, secret in {"ID": LOGIN_ID, "mật khẩu": SECRET, "URL": "dummy-private"}.items()
        if secret in sent or json.dumps(secret, ensure_ascii=False)[1:-1] in sent
    ]
    assert leaked == []


def test_text_from_outside_never_becomes_html(shell, store):
    trap = "<img src=x onerror=\"document.title='hỏng'\">"
    account_id = store.add(f"社{trap}", f"{SITE}/basic", "")
    store.add_events(account_id, [Event("event", LATER, "", f"việc {trap}", f"原 {trap}")])
    text = f"## Tin {trap}\n- **đậm** {trap}\n- [bấm](javascript:document.title='hỏng')\n\n| a | b |\n|---|---|\n| 1 | {trap} |"  # fmt: skip  # noqa: E501
    store.add_summary(account_id, trap, "AI giả", text)
    window = shell()
    window.show_company(account_id)
    window.see("!!document.querySelector('.prose table')")
    assert window.js("document.querySelectorAll('img, .prose a').length") == 0
    assert window.js("document.querySelector('.prose strong').textContent") == "đậm"
    assert window.js("document.title") == "shuukatsu"


def test_nothing_runs_after_the_window_closes(shell, store, settle, monkeypatch):
    window, late = shell(), []
    window.show_page("person")
    window.bridge.call("person", '["given", "dummy"]')
    window.bridge.call("side", "[true]")
    window.close()
    monkeypatch.setattr(store, "set_setting", lambda *args: late.append(args))
    monkeypatch.setattr(store, "accounts", lambda: late.append("accounts") or [])
    window._soon.start()
    settle()  # lâu hơn lúc chờ để tự lưu
    assert late == []


def test_shell_page_never_leaves(shell, settle):
    window = shell()
    window.js(f"location.href = '{SITE}/basic'; window.open('{SITE}/basic'); 1")
    settle(0.5)
    assert QUrl(window.shell.url()).toLocalFile().endswith("index.html")
    assert window.js("document.querySelectorAll('.nav').length") > 0


# --- vỏ ---
def test_company_page_comes_before_mypage(shell, store, site):
    account_id = store.add(NAME, f"{SITE}/home_after_login", "")
    store.add_events(
        account_id,
        [
            Event("deadline", SOON, "23:59", "Nộp ES", "ES締切"),
            Event("selection", LATER, "10:00", "Phỏng vấn", "一次面接"),
        ],
    )
    window = shell()
    assert "Nộp ES" in window.js("document.querySelector('.needs').innerText")
    window.click(f'[data-key="company-{account_id}"]')
    window.see("document.querySelector('h1').textContent === '株式会社サンプル'")
    assert site.gets == []  # chưa mở mypage
    # Hạn gấp chỉ hiện một lần, ở khối trên cùng
    assert window.js("document.querySelector('.needs').innerText").count("Nộp ES") == 1
    assert "Nộp ES" not in window.js("document.querySelector('.events').innerText")
    assert "Phỏng vấn" in window.js("document.querySelector('.events').innerText")


def test_mypage_sits_exactly_on_its_slot(shell, store):
    account_id = store.add(NAME, f"{SITE}/home_after_login", "")
    window = shell()
    window.open_account(account_id)

    def on_slot():
        box = window.js(
            "(() => { const b = document.getElementById('slot')?.getBoundingClientRect();"
            " return b ? [b.left, b.top, b.width, b.height].map(Math.round).join() : '' })()"
        )
        return box == ",".join(map(str, window.slot.geometry().getRect()))

    window.wait(lambda: not window.slot.isHidden(), what="trang mypage hiện ra")
    window.wait(on_slot, what="đúng ô trống")
    window.resize(1000, 700)
    window.wait(on_slot, what="đúng ô sau khi đổi cỡ cửa sổ")
    window.see("shell.dataset.side === 'rail'")  # chật thì cột công ty nhường chỗ
    window.set_chat(False)
    window.see("shell.dataset.side === 'open'")
    window.wait(on_slot, what="đúng ô sau khi ẩn ngăn AI")
    window.click('[data-key="web-detail"]')
    window.see("shown === 'company'")
    assert window.slot.isHidden() and window._current is None


def test_done_can_be_undone(shell, store, wait):
    account_id = store.add(NAME, "", "")
    store.add_events(account_id, [Event("deadline", SOON, "23:59", "Nộp ES", "ES締切")])
    (event,) = store.events(account_id)
    window = shell()
    window.click(f'[data-key="done-{event.id}"]')
    wait(lambda: store.events(account_id)[0].status == "done")
    window.see("!document.querySelector('.needs')")
    window.click('[data-key="undo"]')
    wait(lambda: store.events(account_id)[0].status == "open")
    window.see("!!document.querySelector('.needs')")


def test_find_company_and_side_column(shell, store, wait):
    for name in ("あおば", "みどり", "みずほ"):
        store.add(name, "", "")
    window = shell()
    window.click("#side-toggle")
    wait(lambda: store.get_setting("shell_side") == "0")
    window.see("shell.dataset.side === 'rail'")
    window.bridge.send("key", "search")  # Ctrl+K: mở cột ra trong lúc tìm
    window.see("shell.dataset.side === 'open' && document.activeElement === find")
    window.js("find.value = 'み'; find.dispatchEvent(new Event('input')); 1")
    assert window.js("document.querySelectorAll('.company').length") == 2
    window.js("find.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' })); 1")
    window.see("shown === 'company' && shell.dataset.side === 'rail'")
    assert store.account(window._shown_id).name in ("みどり", "みずほ")
    assert store.get_setting("shell_side") == "0"


def test_companies_can_be_grouped_in_folders(shell, store, wait):
    a, b, c = (store.add(name, "", "") for name in ("あおば", "みどり", "みずほ"))
    cars = store.save_folder(None, "Ô tô", {a, b})
    window = shell()
    inside = f"[data-folder='{cars}'] .company"
    assert window.js(f'document.querySelectorAll("{inside}").length') == 2
    window.click(f'[data-key="folder-{cars}"]')  # đóng lại, và nhớ là đang đóng
    window.see(f'document.querySelectorAll("{inside}").length === 0')
    assert store.folders()[0].is_open is False
    window.js("find.value = 'みどり'; find.dispatchEvent(new Event('input')); 1")
    assert window.js(f'document.querySelectorAll("{inside}").length') == 1  # tìm thì mở ra
    window.js("find.value = 'ô tô'; find.dispatchEvent(new Event('input')); 1")
    assert window.js("document.querySelectorAll('.company').length") == 2  # tìm theo thư mục
    window.js("endFind(); 1")
    window.js("change('side-open', () => {}); 1")  # thả đúng lúc đang chuyển cảnh vẫn phải nhận

    # Kéo công ty thứ ba vào thư mục. Cú thả không được tính là bấm mở công ty
    window.js(
        "(() => { const at = (q) => { const b = document.querySelector(q).getBoundingClientRect();"
        " return { clientX: b.left + 20, clientY: b.top + 10, bubbles: true, button: 0 }; };"
        f" const from = document.querySelector('[data-key=company-{c}]');"
        f" const to = at('[data-key=folder-{cars}]');"
        f" from.dispatchEvent(new PointerEvent('pointerdown', at('[data-key=company-{c}]')));"
        " from.dispatchEvent(new PointerEvent('pointermove', to));"
        " window.sawGhost = document.querySelectorAll('.ghost').length;"
        " from.dispatchEvent(new PointerEvent('pointerup', to));"
        " from.dispatchEvent(new MouseEvent('click', to)); })(); 1"
    )
    wait(lambda: store.account(c).folder_id == cars)
    window.see(f'document.querySelectorAll("{inside}").length === 3')  # thư mục tự mở ra
    assert window.js("window.sawGhost + document.querySelectorAll('.ghost').length") == 1
    assert window._page == "home"
    window.click('[data-key="undo"]')
    wait(lambda: store.account(c).folder_id is None)

    window._drop_folder(cars)
    assert len(store.accounts()) == 3 and store.folders() == []
    window._do_undo()
    assert [store.account(i).folder_id is None for i in (a, b, c)] == [False, False, True]


def test_folder_form(shell, store, site, wait):
    a, b = store.add("あおば", f"{SITE}/basic", ""), store.add("みどり", "", "")
    old = store.save_folder(None, "Cũ", {b})
    window = shell()
    window.open_account(a)
    window.wait(lambda: not window.slot.isHidden(), what="hiện mypage")
    window._new_folder(a)
    window.see("formBox.open && document.activeElement.id === 'folder-name'")
    assert window.slot.isHidden()  # mypage nằm đè lên vỏ, nên phải nhường chỗ cho khung
    assert "đang ở Cũ" in window.js("formBox.innerText")
    window.click('[data-key="form-save"]')  # chưa có tên thì không lưu, khung vẫn mở
    window.see("formBox.open && document.getElementById('folder-name-problem').innerText !== ''")
    window.click(f"#form-box input[value='{b}']")
    window.js("document.getElementById('folder-name').value = ' Mới <b>'; 1")
    window.click('[data-key="form-save"]')
    wait(lambda: len(store.folders()) == 2)
    assert {store.account(i).folder_id for i in (a, b)} == {old + 1}  # một công ty, một thư mục
    window.wait(lambda: not window.slot.isHidden(), what="hiện lại mypage")

    window._edit_folder(old + 1)
    window.see("formBox.open && document.getElementById('folder-name').value === 'Mới <b>'")
    assert window.js("formBox.querySelectorAll('input:checked').length") == 2
    window.click('[data-key="form-cancel"]')
    window.see("!formBox.open")
    window._save_folder(99, "dummy", [a])  # thư mục vừa bị bỏ
    window._save_folder(old, "Cũ", [a, 99, "dummy", True])
    assert store.account(a).folder_id == old and len(store.folders()) == 2


def test_event_form(shell, store, wait):
    store.add("あおば", "", "")
    b = store.add("みどり", "", "")
    window = shell()
    window._add_event(b)
    window.see("formBox.open && document.activeElement.id === 'event-title'")
    assert window.js("document.getElementById('event-company').value") == str(b)
    window.click('[data-key="form-save"]')  # chưa ghi việc gì
    window.see("document.getElementById('event-title-problem').innerText !== ''")
    window.js("document.getElementById('event-title').value = 'Nộp ES <b>'; 1")
    window.js("document.getElementById('event-time').value = '25:00'; 1")
    window.click('[data-key="form-save"]')
    window.see("document.getElementById('event-time-problem').innerText !== ''")
    window.js("document.getElementById('event-time').value = '９：３０'; 1")  # gõ bằng bộ gõ Nhật
    window.click('[data-key="event-kind-selection"]')
    window.click('[data-key="event-track-ri"]')
    window.click('[data-key="month-next"]')
    window.click(".month-day:not([data-other])")
    window.click('[data-key="form-save"]')
    wait(lambda: store.events(b))
    [event] = store.events(b)
    today = date.today()
    first = date(today.year + today.month // 12, today.month % 12 + 1, 1)
    assert (event.title, event.kind, event.topic, event.track) == (
        "Nộp ES <b>",
        "selection",
        "intern",
        "ri",
    )
    assert (event.day, event.time) == (first.isoformat(), "09:30")
    window.see("!formBox.open")

    good = (b, "dummy", "event", "other", "", "2027-01-05", "")
    for i, bad in ((0, 99), (1, "  "), (2, "x"), (3, "x"), (4, "x"), (5, "2027-02-30"), (6, "9h")):
        window._save_event(*good[:i], bad, *good[i + 1 :])
    assert len(store.events(b)) == 1
    window._save_event(*good)
    window._save_event(*good)
    assert len(store.events(b)) == 2
    window.see("document.getElementById('toast').innerText.includes('đã có rồi')")


def test_calendar_with_the_keyboard(shell, store):
    store.add("あおば", "", "")
    window = shell()
    window._add_event()
    window.see("formBox.open")
    press = """((from, key) => {
        const [box, day] = calendar();
        document.body.append(box);
        const at = new Date(from);
        while (day() !== isoDay(at)) {
            const back = day() > isoDay(at) ? 'ArrowLeft' : 'ArrowRight';
            box.querySelector('[tabindex="0"]').dispatchEvent(
                new KeyboardEvent('keydown', { key: back, bubbles: true }));
        }
        box.querySelector('[tabindex="0"]').dispatchEvent(
            new KeyboardEvent('keydown', { key, bubbles: true }));
        box.remove();
        return day();
    })"""
    for start, key, end in (
        ("2027/01/31", "PageDown", "2027-02-28"),
        ("2027/01/01", "PageUp", "2026-12-01"),
        ("2026/12/31", "ArrowRight", "2027-01-01"),
        ("2027/01/03", "ArrowUp", "2026-12-27"),
    ):
        assert window.js(f"{press}('{start}', '{key}')") == end
    times = {"": "", "9": "09:00", "930": "09:30", "14:05": "14:05", "24:00": None, "9h": None}
    for text, wanted in times.items():
        assert window.js(f"JSON.stringify(readTime('{text}'))") == json.dumps(wanted)


def test_home_lists_what_is_coming(shell, store):
    account_id = store.add(NAME, "", "")
    week = f"{datetime.now() + timedelta(days=6):%Y-%m-%d}"
    store.add_events(
        account_id,
        [
            Event("deadline", SOON, "23:59", "Nộp ES", "ES締切"),
            Event("event", week, "14:00", "Gặp kỹ sư", "座談会"),
            Event("selection", LATER, "10:00", "Phỏng vấn", "一次面接"),
        ],
    )
    window = shell()
    assert window.js("document.querySelector('h1').textContent") == "Sự kiện sắp tới"
    text = window.js("main.innerText")
    order = [text.index(word) for word in ("Nộp ES", "7 ngày tới", "Gặp kỹ sư", "Phỏng vấn")]
    assert order == sorted(order) and text.count("Nộp ES") == 1
    top = window.js(
        "[...document.querySelectorAll('#side-home .nav')].map((n) => n.dataset.key).join()"
    )
    assert top == "nav-home,nav-dashboard"


def test_update_all_shows_each_company(shell, store, add, fake_ai, monkeypatch):  # noqa: F811
    seen, run = threading.Event(), Job.run
    # AI giả chỉ trả lời sau khi vỏ đã kịp hiện là đang chờ AI
    monkeypatch.setattr(Job, "run", lambda job: (seen.wait(20), run(job))[1])
    ok, stuck = add(NAME, f"{SITE}/basic"), add("架空", f"{SITE}/captcha")
    store.set_setting("update_all_mail_ok", "1")
    window = shell()
    assert window.js("document.querySelectorAll('[data-key=update]').length") == 0
    window.show_page("dashboard")
    window.click('[data-key="update"]')
    window.see("store.update.running && document.querySelectorAll('.step').length === 2")
    asking = "!!document.querySelector('.step[data-state=asking]')"
    window.wait(
        lambda: window.js(asking), timeout=60, what="đang chờ AI"
    )  # máy bận thì mở trang rất lâu
    seen.set()
    window.wait(lambda: not window.updater.running, timeout=40, what="cập nhật xong")
    states = {
        (row["id"], row["state"])
        for name, raw in window.payloads
        if name == "update"
        for row in json.loads(raw)["rows"]
    }
    assert {(ok, "opening"), (ok, "asking"), (ok, "done"), (stuck, "attention")} <= states
    window.see(f"store.home.urgent.some((i) => i.id === {stuck} && i.kind === 'site')")
    window.show_page("home")
    window.see("document.querySelector('.head').innerText.includes('Vừa cập nhật 2 công ty')")
    window.show_company(ok)
    window.see("!!document.querySelector('.summary')?.innerText.includes('thử')")
    assert len(fake_ai) == 1


def test_update_one_company_and_one_track(shell, store, add, fake_ai):  # noqa: F811
    ok, stuck = add(NAME, f"{SITE}/basic"), add("架空", f"{SITE}/captcha")
    store.set_setting("update_all_mail_ok", "1")
    store.set_setting("view_track", "ri")
    window = shell()
    window.updater.outcomes = [Outcome(stuck, "架空", "Có CAPTCHA.", True)]  # của lượt trước
    menus = []
    window._popup = lambda _x, _y, *items: menus.append(items)
    window.show_company(ok)
    window.click('[data-key="update-more"]')
    window.wait(lambda: menus)
    assert [text for text, _slot in menus[0]] == ["Chỉ cập nhật Bunkei", "Chỉ cập nhật Rikei"]
    menus[0][0][1]()
    assert window.updater.running and window.updater.view.track == "bun"
    assert window.updater.total == 1
    window.see("document.querySelector('[data-key=update]').disabled")
    window.wait(lambda: not window.updater.running, timeout=60, what="cập nhật xong")
    assert [o.account_id for o in window.updater.outcomes] == [ok]
    assert store.get_setting("view_track") == "ri"  # khối đang xem không đổi
    # Cảnh báo của công ty kia không mất chỉ vì vừa cập nhật công ty này
    window.see(f"store.home.urgent.some((i) => i.id === {stuck} && i.kind === 'site')")
    window.see("!document.querySelector('[data-key=update]').disabled")
    assert "Mới trên mypage" not in window.js("document.getElementById('main').innerText")
    window._start_update(0, "dummy")
    assert not window.updater.running


def test_chat_sessions_on_the_company_page(shell, store, fake_ai, wait):  # noqa: F811
    account_id = store.add(NAME, f"{SITE}/basic?code=dummy-private", LOGIN_ID, "ghi chú dummy")
    vault.set_password(account_id, SECRET)
    store.add_events(account_id, [Event("deadline", SOON, "23:59", "Nộp ES", "ES締切")])
    store.add_summary(account_id, "マイページ", "AI giả", "## Tin mới\nđã có video")
    window = shell()
    assert window.js("chatBox.hidden && chatToggle.hidden")  # trang đầu không của công ty nào
    window.show_company(account_id)
    window.see("shown === 'company' && !!document.getElementById('ask')")

    # Hỏi ngay ở trang chi tiết, chưa mở mypage. AI chỉ nhận dữ liệu đã lọc
    question = json.dumps(f"Khi nào? {LOGIN_ID} {SECRET}")
    window.js(f"document.getElementById('ask').value = {question}; 1")
    window.click('#chat [data-key="send"]')
    window.see("document.querySelectorAll('.bubble').length === 2 && store.chat.ready")
    (prompt,) = fake_ai
    assert "Nộp ES" in prompt and "đã có video" in prompt and "ghi chú dummy" in prompt
    (first,) = store.chats(account_id)
    saved = json.dumps([first.title, *store.chat(first.id).messages], ensure_ascii=False)
    for secret in (LOGIN_ID, SECRET, "dummy-private"):
        assert secret not in prompt and secret not in saved
    assert "Khi nào?" in first.title and [m[0] for m in store.chat(first.id).messages] == [
        "user",
        "ai",
    ]

    # Phiên mới không thấy phiên cũ, và câu hỏi nối tiếp thì có gửi kèm
    window.click('[data-key="chat-new"]')
    window.see("!document.querySelector('.bubble')")
    window.ai.start("câu hai", False)
    wait(lambda: len(fake_ai) == 2 and not window.ai.busy())
    assert "Khi nào?" not in fake_ai[1]
    window.ai.start("câu ba", False)
    wait(lambda: len(fake_ai) == 3 and not window.ai.busy())
    assert '"chu": "câu hai"' in fake_ai[2]
    assert len(store.chats(account_id)) == 2

    # Danh sách phiên: đổi tên, xóa, hoàn tác, mở lại
    window.click('[data-key="chat-list"]')
    window.click(f'[data-key="chat-name-{first.id}"]')
    window.js(
        "(() => { const b = document.getElementById('chat-name'); b.value = 'Hạn ES';"
        " b.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' })); })(); 1"
    )
    wait(lambda: store.chat(first.id).title == "Hạn ES")
    window.click(f'[data-key="chat-delete-{first.id}"]')
    wait(lambda: store.chat(first.id) is None)
    window.click('[data-key="undo"]')
    wait(lambda: store.chat(first.id) is not None)
    window.click(f'[data-key="chat-{first.id}"]')
    window.see(f"store.chat.id === {first.id} && document.querySelectorAll('.bubble').length === 2")
    store.delete(account_id)
    assert store.chat(first.id) is None  # xóa công ty thì phiên chat cũng mất


def test_chat_about_every_company_on_the_dashboard(shell, store, fake_ai, wait, monkeypatch):  # noqa: F811
    other_id, other_secret = "dummy-id-two", "dummy-password-two"
    a = store.add(NAME, f"{SITE}/basic?code=dummy-private", LOGIN_ID, "ghi chú dummy")
    b = store.add("架空", "", other_id)
    vault.set_password(a, SECRET)
    vault.set_password(b, other_secret)
    store.add_events(a, [Event("deadline", SOON, "23:59", "Nộp ES", "ES締切", track="ri")])
    store.update(b, login_fails=2)
    long_ago = f"{datetime.now() - timedelta(days=90):%Y-%m-%d}"
    store.add_events(b, [Event("event", long_ago, "", "Buổi đã lâu", "説明会")])
    store.add_summary(b, "マイページ", "AI giả", f"## Tin mới\nđã có video {other_id}")
    store.record_top_page(b, "ようこそ")
    store.record_top_page(b, f"ようこそ\n新しいお知らせ {other_secret}")
    window = shell()
    assert window.js("chatToggle.hidden")
    window.show_page("dashboard")
    window.see("shown === 'dashboard' && !chatBox.hidden && !!document.getElementById('ask')")

    question = json.dumps(f"Tuần này? {other_id} {SECRET}")
    window.js(f"document.getElementById('ask').value = {question}; 1")
    window.click('#chat [data-key="send"]')
    window.see("document.querySelectorAll('.bubble').length === 2 && store.chat.ready")
    (prompt,) = fake_ai
    for known in (
        NAME,
        "架空",
        "Nộp ES",
        "Rikei",
        "đã có video",
        "新しいお知らせ",
        "ghi chú dummy",
    ):
        assert known in prompt
    assert "đăng nhập thất bại" in prompt and "Buổi đã lâu" not in prompt
    (chat,) = store.chats(EVERYONE)
    chat = store.chat(chat.id)
    saved = json.dumps([chat.title, *chat.messages], ensure_ascii=False)
    for secret in (LOGIN_ID, SECRET, other_id, other_secret, "dummy-private", SITE):
        assert secret not in prompt and secret not in saved
    assert store.unread_news()[b]  # hỏi AI không có nghĩa là đã xem
    assert store.chats(a) == [] == store.chats(b)

    # Trang công ty có phiên riêng, quay lại Dashboard thì phiên chung còn nguyên
    window.show_company(a)
    window.see("shown === 'company' && !document.querySelector('.bubble')")
    window.show_page("dashboard")
    window.see("shown === 'dashboard' && document.querySelectorAll('.bubble').length === 2")
    window._delete_chat(chat.id)
    assert store.chats(EVERYONE) == []
    window.ai.put_back(chat)
    assert store.chat(chat.id) == chat
    store.delete(a)
    assert store.chats(EVERYONE)  # xóa một công ty không mất phiên chung

    # Không đọc được mật khẩu của một công ty thì không biết phải lọc gì, nên không gửi
    monkeypatch.setattr(ai_job, "secrets_of", lambda _account: None)
    window.ai.start("câu nữa", False)
    assert len(fake_ai) == 1 and "Credential Manager" in window.ai.messages()[-1].text


def test_no_chat_on_an_empty_dashboard(shell, store):
    window = shell()
    window.show_page("dashboard")
    window.see("shown === 'dashboard' && chatBox.hidden && chatToggle.hidden")
    store.add(NAME, "", "")
    window._refresh()
    window.see("!chatBox.hidden && !chatToggle.hidden")


def test_old_chats_survive_the_upgrade(tmp_path):
    """Bảng chats của bản trước không cho phép trống công ty."""
    path = tmp_path / "old.db"
    store = Store(path)
    account_id = store.add(NAME, "", "")
    chat_id = store.add_chat(account_id, "dummy")
    store.add_chat_message(chat_id, "user", "câu hỏi dummy")
    before = store.chat(chat_id)
    store.close()
    old = sqlite3.connect(path)  # khóa ngoại mặc định tắt
    old.executescript(
        "CREATE TABLE c (id INTEGER PRIMARY KEY AUTOINCREMENT, account_id INTEGER NOT NULL"
        " REFERENCES accounts(id) ON DELETE CASCADE, title TEXT NOT NULL,"
        " updated_at TEXT NOT NULL);"
        "INSERT INTO c SELECT * FROM chats; DROP TABLE chats; ALTER TABLE c RENAME TO chats;"
    )
    old.close()
    for _ in range(2):  # lần mở sau không đổi gì nữa
        store = Store(path)
        assert store.chat(chat_id) == before and store.chats(account_id)[0].id == chat_id
        store.close()
    store = Store(path)
    everyone = store.add_chat(EVERYONE, "chung")
    assert store.chat(everyone).account_id == EVERYONE
    store.delete(account_id)
    assert store.chat(chat_id) is None and store.chat(everyone)
    left = store._db.execute("SELECT COUNT(*) FROM chat_messages").fetchone()[0]
    assert left == 0  # xóa vẫn kéo theo tin nhắn, tức là khóa ngoại còn đúng
    store.close()


def test_answer_goes_to_its_own_session(shell, store, fake_ai, monkeypatch, wait):  # noqa: F811
    """Hỏi xong sang công ty khác: câu trả lời vẫn vào đúng phiên đã hỏi."""
    seen, run = threading.Event(), Job.run
    monkeypatch.setattr(Job, "run", lambda job: (seen.wait(20), run(job))[1])
    a, b = store.add(NAME, "", ""), store.add("架空", "", "")
    window = shell()
    window.show_company(a)
    window.ai.start("hỏi A", False)
    assert window.ai.busy()
    window.show_company(b)
    assert window.ai.messages() == [] and "phiên khác" in window.ai.hint()
    seen.set()
    wait(lambda: not window.ai.busy())
    assert store.chats(b) == [] and len(store.chat(store.chats(a)[0].id).messages) == 2


def test_summary_from_the_chat_panel(shell, store, add, fake_ai):  # noqa: F811
    account_id = add(NAME, f"{SITE}/basic")
    window = shell()
    window.open_account(account_id)
    window.wait(lambda: window._opened and window._current.at_top(), what="đăng nhập xong")
    window.click('[data-key="summarize"]')
    window.wait(lambda: store.summaries(account_id), what="có bản tóm tắt")
    window.see("document.querySelector('.bubble[data-role=ai]')?.innerText.includes('thử')")
    assert [e.title for e in store.events(account_id)] == ["Nộp ES"]
    # Phóng to thì ngăn AI che hết, trang mypage phải nhường chỗ
    window.wait(lambda: not window.slot.isHidden(), what="trang mypage hiện ra")
    window.click('[data-key="chat-max"]')
    window.wait(lambda: window.slot.isHidden(), what="trang mypage nhường chỗ")
    window.see("chatBox.hasAttribute('data-wide') && !!document.querySelector('.sessions')")
    window.click('[data-key="chat-max"]')
    window.wait(lambda: not window.slot.isHidden(), what="trang mypage trở lại")
    window.js("grip.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowLeft'})); 1")
    window.wait(lambda: store.get_setting("chat_width") == "384", what="nhớ bề rộng")


class FakeAI:
    label = "AI giả"

    def ask(self, prompt, _runner):
        assert NAME not in prompt  # nút Thử không gửi dữ liệu nào
        return "OK"


def test_settings_page(shell, store, qapp, monkeypatch, wait, tmp_path):
    monkeypatch.setattr(ai, "gemini_models", lambda _runner: {"dummy-a": "A", "dummy-b": "B"})
    store.set_setting("gemini_model", "khac-han-dummy")  # agy không còn model này
    store.add(NAME, "", "")
    window = shell()
    window.show_page("settings")
    window.see("shown === 'settings' && !!document.querySelector('.pref-note')")
    assert store.get_setting("gemini_model") == "dummy-a"
    assert "khac-han-dummy" in window.js("document.querySelector('.pref-note').textContent")

    def pick(selector, value):
        window.js(
            f"(() => {{ const s = document.querySelector('[data-key={selector}]');"
            f" s.value = '{value}'; s.dispatchEvent(new Event('change')); }})(); 1"
        )

    pick("model", "dummy-b")
    pick("timeout", "300")
    wait(lambda: store.get_setting("gemini_model") == "dummy-b")
    wait(lambda: store.get_setting("ai_timeout") == "300")
    pick("cache_mb", "100")
    pick("scan_days", "0")
    wait(lambda: (store.get_setting("cache_mb"), store.get_setting("scan_days")) == ("100", "0"))
    window.see("store.settings.cache.endsWith(' MB')")
    window.click('[data-key="clear-cache"]')
    window.see("document.getElementById('toast').innerText.includes('Đã dọn bộ nhớ đệm')")
    window.click('[data-key="theme-dark"]')
    window.see("document.documentElement.dataset.mode === 'dark'")
    window.click('[data-key="provider-claude"]')
    window.see("store.settings.provider === 'claude' && store.settings.models.length === 4")

    monkeypatch.setattr(ai, "codex_models", lambda _runner: {"gpt-dummy": "GPT"})
    window.click('[data-key="provider-codex"]')
    window.see("store.settings.provider === 'codex' && store.settings.models.length === 2")
    pick("model", "gpt-dummy")
    wait(lambda: store.get_setting("codex_model") == "gpt-dummy")
    window.click('[data-key="provider-claude"]')
    window.see("store.settings.provider === 'claude'")

    # Không có trong danh sách thì bỏ qua, kể cả tên cài đặt lạ
    for name, value in (
        ("model", "--dummy"),
        ("timeout", "1"),
        ("cache_mb", "5"),
        ("view_track", "bun"),
        ("x", ""),
    ):
        window.prefs.set(name, value)
    assert store.get_setting("claude_model") == "" and store.get_setting("view_track") == ""

    monkeypatch.setattr(ai_job, "make_provider", lambda *_: FakeAI())
    window.click('[data-key="test-ai"]')
    window.see("store.settings.note.tone === 'good' && !store.settings.testing")
    window.prefs.save_copy(tmp_path / "ban-sao.db")
    assert backup.is_good(tmp_path / "ban-sao.db")
    window.see("document.getElementById('toast').innerText.includes('ban-sao.db')")

    window.click('[data-key="language-ja"]')
    window.see("words.language === 'ja' && document.documentElement.lang === 'ja'")
    assert store.get_setting("language") == "ja" and i18n.language() == "ja"
    assert window.js("document.querySelector('[data-key=language-ja]').checked")


def test_connecting_ai_with_a_key(shell, store, monkeypatch, wait):
    """Vỏ chỉ thấy tên máy chủ và model. Địa chỉ đầy đủ và key ở lại trong hộp thoại Qt."""
    opened = []

    class FakeDialog:
        def __init__(self, _parent, _store):
            opened.append(1)

        def exec(self):
            store.set_setting("api_url", "https://api.example.com/dummy-path/v1")
            store.set_setting("api_model", "dummy-model")
            vault.set_ai_key("api.example.com", "sk-dummy-key")
            return True

    monkeypatch.setattr(preferences, "ApiDialog", FakeDialog)
    window = shell()
    window.show_page("settings")
    window.click('[data-key="provider-api"]')
    window.see("store.settings.provider === 'api' && !document.querySelector('[data-key=model]')")
    assert "Chưa nối" in window.js("document.body.innerText")
    window.click('[data-key="setup-api"]')
    window.see("document.body.innerText.includes('api.example.com, dummy-model')")
    known = window.js("JSON.stringify(store)")
    assert opened == [1] and "sk-dummy-key" not in known and "dummy-path" not in known

    class Reader:
        label = "AI giả"
        answer = "OK"

        def ask(self, prompt, _runner):
            assert prompt == trial.question()
            return self.answer

    monkeypatch.setattr(ai_job, "make_provider", lambda *_: Reader())
    window.click('[data-key="test-ai"]')
    window.see("store.settings.note.text.includes('đọc sai hạn') && !store.settings.testing")
    days = [("2099-01-21", "23:59"), ("2099-01-26", "12:00")]
    Reader.answer = json.dumps({"su_kien": [{"ngay": day, "gio": at} for day, at in days]})
    window.click('[data-key="test-ai"]')
    window.see("store.settings.note.tone === 'good'")


def test_dashboard_page(shell, store, wait):
    first, other = store.add(NAME, "", ""), store.add("架空", "", "")
    store.save_folder(None, "Nhóm giả", {other})
    store.add_events(first, [Event("deadline", SOON, "23:59", "Nộp ES", track="ri", topic="senko")])
    store.add_events(other, [Event("event", LATER, "10:00", "Buổi giới thiệu", topic="seminar")])
    es, meeting = (e.id for e in store.events())
    store.update(first, stage="entry", stage_hint="es")
    window = shell()
    window.click('[data-key="nav-dashboard"]')
    window.see("shown === 'dashboard' && document.querySelectorAll('.mark').length === 2")
    assert window.slot.isHidden()  # không còn trang Qt nào đè lên vỏ
    names = "[...document.querySelectorAll('.pack h3')].map((n) => n.firstChild.data).join()"
    assert window.js(names) == "Senko,Seminar"

    # Vạch nằm đúng ngày, chỉ vào hoặc Tab tới thì hiện chi tiết, bấm thì mở công ty
    left = window.js(
        "chartMarks.find((m) => m.deadline).left / document.getElementById('chart').clientWidth"
    )
    days = window.js("chartMarks.length && daysShown(document.getElementById('chart').clientWidth)")
    assert abs(left * days - 3) < 0.05  # 23:59 của ngày kia
    window.js("showMark(document.querySelector('.mark')); 1")
    assert "Nộp ES" in window.js("document.getElementById('chart-card').innerText")

    window.click('[data-key="track-bun"]')  # hạn của khối kia bị ẩn, nhưng vẫn được nhắc
    window.see("document.querySelectorAll('.mark').length === 1")
    assert "1 việc của Rikei" in window.js("document.querySelector('.head').innerText")
    window.click('[data-key="track-"]')
    window.click('[data-key="topic-seminar"]')
    window.see("document.querySelectorAll('.pack .event').length === 1")
    window.click('[data-key="topic-"]')

    window.click('[data-key="pick"]')
    window.click('[data-key^="pick-folder-"]')  # bỏ chọn cả thư mục
    window.see("document.querySelectorAll('.mark').length === 1")
    assert store.get_setting("view_hidden") == str(other)
    assert window.js("!!document.getElementById('company-picks')")  # vẽ lại mà khung lọc vẫn mở
    # Công ty còn chọn dàn ra hàng ngang, dưới dòng nhóm. Bấm x là bỏ chọn
    chips = "[...document.querySelectorAll('.chosen')].map((n) => n.innerText.trim()).join()"
    assert (
        window.js(chips).startswith(NAME)
        and window.js("document.querySelectorAll('.chosen').length") == 1
    )
    assert window.js(
        "document.querySelector('[data-key=topic-]').getBoundingClientRect().bottom"
        " <= document.querySelector('[data-key=pick]').getBoundingClientRect().top"
    )
    window.click(f'[data-key="drop-{first}"]')
    wait(lambda: store.get_setting("view_hidden") == f"{first} {other}")
    window.click('[data-key="pick-all"]')
    wait(lambda: store.get_setting("view_hidden") == "")
    window.see("document.querySelectorAll('.chosen').length === 0")

    window.click(f'[data-key="done-{es}"]')
    window.see("document.querySelectorAll('.mark').length === 1")
    window.click('[data-key="undo"]')
    window.see("document.querySelectorAll('.mark').length === 2")

    menus = []
    window._popup = lambda _x, _y, *items: menus.append(items)
    window.click(f'[data-key="tag-{meeting}"]')
    wait(lambda: menus)
    next(item for item in menus.pop() if item and item[0] == "Intern")[1]()
    window.see(f"{names}.includes('Intern')")
    window.click(f'[data-key="member-stage-{first}"]')
    wait(lambda: menus)
    assert menus[0][0][0] == "Đúng, đang ở ES"
    menus[0][0][1]()
    wait(lambda: store.stages()[first] == "es")

    window._show_companies([first, "x", 999, True], False)  # chỉ nhận số của công ty có thật
    assert store.get_setting("view_hidden") == str(first)


def test_answers_page(shell, store, wait):
    company = store.add(NAME, "", "")
    window = shell()
    window.click('[data-key="nav-answers"]')
    window.see("shown === 'answers'")

    def write(field, text):
        window.js(
            f"(() => {{ const f = document.getElementById('answer-{field}');"
            f" f.value = {json.dumps(text)}; f.dispatchEvent(new Event('input')); }})(); 1"
        )

    window.click('[data-key="new-answer"]')
    window.see("!!document.getElementById('answer-text')")
    write("text", "五文字です。\nあ")
    assert window.js("document.getElementById('answer-count').textContent") == "7 chữ"
    window.see("document.getElementById('answer-state').textContent.includes('cả câu hỏi')")
    assert store.answers() == []
    window.js("document.getElementById('answer-text').dataset.same = '1'; 1")
    write("topic", "志望動機")
    write("limit", "5")
    window.js(
        f"(() => {{ const f = document.getElementById('answer-company'); f.value = {company};"
        " f.dispatchEvent(new Event('change')); })(); 1"
    )
    wait(lambda: store.answers() and store.answers()[0].account_id == company)
    answer = store.answers()[0]
    assert (answer.topic, answer.text, answer.char_limit) == ("志望動機", "五文字です。\nあ", 5)
    window.see("document.querySelectorAll('.answer').length === 1")
    assert "quá 2 chữ" in window.js("document.getElementById('answer-count').textContent")
    # Tự lưu không được dựng lại ô đang gõ
    assert window.js("document.getElementById('answer-text').dataset.same") == "1"

    # Viết dở mà bỏ đi thì chữ vẫn còn
    window.click('[data-key="new-answer"]')
    window.see(
        "store.answers.editor.id === 0 && document.getElementById('answer-text').value === ''"
    )
    write("text", "viết dở")
    window.click('[data-key="nav-home"]')
    wait(lambda: len(store.answers()) == 2)
    assert {a.topic for a in store.answers()} == {"志望動機", "Chưa ghi câu hỏi"}
    window.see("shown === 'home' && store.answers === null")

    window.click('[data-key="nav-answers"]')
    window.click(f'[data-key="answer-{answer.id}"]')
    window.see("!!document.getElementById('answer-text')")
    window.click("#answer-delete")
    wait(lambda: len(store.answers()) == 1)
    window.click('[data-key="undo"]')
    wait(lambda: len(store.answers()) == 2)
    assert store.answer(answer.id) == answer


def test_answer_has_save_and_close_buttons(shell, store, wait):
    window = shell()
    window.click('[data-key="nav-answers"]')
    window.click('[data-key="new-answer"]')
    window.see("!!document.getElementById('answer-text')")
    state = "document.getElementById('answer-state')"

    def write(field, text):
        window.js(
            f"(() => {{ const f = document.getElementById('answer-{field}');"
            f" f.value = {json.dumps(text)}; f.dispatchEvent(new Event('input')); }})(); 1"
        )

    # Thiếu ô nào thì nói rõ và đưa con trỏ tới ô đó
    for field, text in (("topic", "志望動機"), ("text", "dummy trả lời")):
        window.click('[data-key="answer-save"]')
        window.see(f"document.activeElement.id === 'answer-{field}' && {state}.dataset.bad === ''")
        assert store.answers() == []
        write(field, text)
    window.click('[data-key="answer-save"]')
    window.see("document.querySelector('.toast').innerText.includes('Đã lưu vào Kho ES')")
    assert [a.text for a in store.answers()] == ["dummy trả lời"]
    window.see(f"{state}.textContent === 'Đã lưu' && !('bad' in {state}.dataset)")

    # Gõ rồi xóa lại như cũ thì chữ Đang lưu... cũng phải hết
    write("text", "dummy trả lời!")
    write("text", "dummy trả lời")
    window.see(f"{state}.textContent === 'Đã lưu'")

    # Đóng ngay sau khi gõ thì chữ vừa gõ vẫn được lưu
    write("text", "dummy bản sửa")
    window.click('[data-key="answer-close"]')
    window.see("store.answers.editor === null && !document.getElementById('answer-text')")
    assert [a.text for a in store.answers()] == ["dummy bản sửa"]
    # Mỗi màn hình một nút chính
    assert window.js("document.querySelectorAll('.page .btn-main').length") == 1


ES = "発注表を作りました。項目を8個から3個に減らしました。"
SHORT = "発注表を作り、項目を3個に減らした。"


@pytest.fixture
def es_ai(monkeypatch):
    """AI giả cho Kho ES: `prompts` là những gì đã gửi, `answers` là các câu trả lời tới lượt."""

    class FakeAI:
        label = "AI giả"
        prompts, answers = [], []
        go = threading.Event()

        def ask(self, prompt, runner):
            self.prompts.append(prompt)
            while not self.go.wait(0.05):  # như Runner thật: bấm Dừng là thôi ngay
                if runner.cancelled:
                    raise ai.AIError("Đã hủy.")
            answer = self.answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return json.dumps(answer, ensure_ascii=False)

    fake = FakeAI()
    fake.go.set()
    monkeypatch.setattr(ai_job, "make_provider", lambda *_: fake)
    monkeypatch.setattr(ai, "RETRY_AFTER", 0)
    return fake


def said(text="", *notes):
    notes = [{"goc": a, "sua": b, "ly_do": "vì thế"} for a, b in notes]
    return {"gop_y": notes, "can_bo_sung": [], "ban_viet": text}


def test_es_suggestions_wait_for_a_click(shell, store, es_ai):
    company = store.add(NAME, "", LOGIN_ID)
    answer_id = store.save_answer(None, company, "ガクチカ", f"{ES}{LOGIN_ID}", 0)
    real = ("発注表を作りました。", "私は発注表を作成しました。")
    es_ai.answers = [said("", real, ("ない文", "x"))]
    window = shell()
    window.show_page("answers")
    window.click(f'[data-key="answer-{answer_id}"]')
    text = "document.getElementById('answer-text').value"

    # Lần đầu phải đồng ý gửi. Không đồng ý thì không gửi gì
    window.click('[data-key="help-review"]')
    window.click('[data-key="help-no"]')
    window.see("!document.querySelector('.help-box')")
    assert es_ai.prompts == []
    window.click('[data-key="help-review"]')
    window.click('[data-key="help-yes"]')
    window.see("document.querySelectorAll('.help-notes li').length === 2")
    assert LOGIN_ID not in es_ai.prompts[0] and "8個" in es_ai.prompts[0]
    assert store.answer(answer_id).text == f"{ES}{LOGIN_ID}"  # chưa bấm thì bài còn nguyên

    # Chỉ góp ý nào có thật trong bài mới dùng được, và bấm lần nữa là trả lại
    assert window.js("document.querySelectorAll('.help-use').length") == 1
    window.click('[data-key="help-use-0"]')
    window.see(f"{text}.startsWith('私は発注表を作成しました。項目')")
    window.wait(lambda: store.answer(answer_id).text.startswith("私は発注表を作成"))
    window.click('[data-key="help-use-0"]')
    window.wait(lambda: store.answer(answer_id).text == f"{ES}{LOGIN_ID}")
    # Người dùng tự sửa đoạn đó thì nút tắt
    window.js(
        "(() => { const f = document.getElementById('answer-text');"
        " f.value = 'dummy khác'; f.dispatchEvent(new Event('input')); })(); 1"
    )
    window.see("document.querySelector('.help-use').disabled")

    # Đi chỗ khác rồi quay lại thì kết quả vẫn còn, và không hỏi đồng ý lần nữa
    window.show_page("home")
    window.show_page("answers")
    window.click(f'[data-key="answer-{answer_id}"]')
    window.see("document.querySelectorAll('.help-notes li').length === 2")
    window.click('[data-key="help-close"]')
    window.see("!document.querySelector('.help-found')")
    es_ai.answers = [said()]
    window.click('[data-key="help-review"]')
    window.see("document.querySelector('.help-found')?.innerText.includes('không thấy chỗ nào')")


def test_es_shortening_asks_once_more_and_keeps_the_old_text(shell, store, es_ai):
    store.set_setting("es_ai", es_ai.label)
    answer_id = store.save_answer(None, None, "ガクチカ", ES, 20)
    es_ai.answers = [said("長" * 25), said(SHORT, ("8個から", ""))]
    window = shell()
    window.show_page("answers")
    window.click(f'[data-key="answer-{answer_id}"]')
    window.click('[data-key="help-fit"]')
    window.see(f"document.querySelector('.help-text')?.textContent === '{SHORT}'")
    first, second = es_ai.prompts
    assert "18〜20字" in first and "<ban_truoc>\n" not in first.data
    assert "thừa 5 chữ" in second.data
    window.click('[data-key="help-keep"]')
    window.wait(lambda: len(store.answers()) == 2)
    assert {a.text for a in store.answers()} == {ES, SHORT}
    window.click('[data-key="undo"]')
    window.wait(lambda: len(store.answers()) == 1)
    window.click('[data-key="help-use-all"]')
    window.wait(lambda: store.answer(answer_id).text == SHORT)
    # Giờ đã vừa thì không gửi nữa, chỉ nói lý do
    window.click('[data-key="help-fit"]')
    window.see("document.getElementById('answer-state').textContent.includes('đã vừa')")
    assert len(es_ai.prompts) == 2
    window.click('[data-key="help-use-all"]')
    window.wait(lambda: store.answer(answer_id).text == ES)


def test_es_draft_for_a_new_question(shell, store, es_ai):
    store.set_setting("es_ai", es_ai.label)
    company = store.add(NAME, "", "", note="ghi chú dummy")
    window = shell()
    window.show_page("answers")
    window.click('[data-key="new-answer"]')
    window.see("!!document.getElementById('answer-text')")

    def write(field, text, event="input"):
        window.js(
            f"(() => {{ const f = document.getElementById('answer-{field}');"
            f" f.value = {json.dumps(text)}; f.dispatchEvent(new Event('{event}')); }})(); 1"
        )

    state = "document.getElementById('answer-state').textContent"
    window.click('[data-key="help-draft"]')
    window.see(f"{state}.includes('Ghi câu hỏi trước')")
    write("topic", "志望動機")
    window.click('[data-key="help-draft"]')
    window.see(f"{state}.includes('Kho chưa có câu nào khác')")
    assert es_ai.prompts == []

    store.save_answer(None, None, "ガクチカ", ES, 0)
    window._push_sheet()
    window.see("store.answers.rows.length === 1")
    write("company", company, "change")
    draft = said("【要記入：製品名】に惹かれました。", ("項目を8個から3個に減らしました。", ""))
    es_ai.go.clear()
    es_ai.answers = [draft]
    window.click('[data-key="help-draft"]')
    window.see("!!document.querySelector('.help-wait')")
    # Trong lúc chờ vẫn gõ được, và câu khác thì chưa nhờ được
    window.click('[data-key="new-answer"]')
    window.see("document.querySelector('[data-key=help-draft]').disabled")
    es_ai.go.set()
    window.see("!document.querySelector('[data-key=help-draft]').disabled")
    sent = es_ai.prompts[0].data
    assert NAME in sent and "ghi chú dummy" in sent and "8個" in sent

    write("topic", "志望動機")
    es_ai.answers = [draft]
    window.click('[data-key="help-draft"]')
    window.see("document.querySelector('.help-found')?.innerText.includes('Từ: ガクチカ')")
    window.click('[data-key="help-use-all"]')
    window.see("!document.getElementById('answer-holes').hidden")
    window.wait(lambda: len(store.answers()) == 2)
    window.see("!!document.querySelector('.help-found')")  # vừa được lưu, có số, kết quả còn đó


def test_es_help_can_stop_and_points_at_the_text(shell, store, es_ai):
    store.set_setting("es_ai", es_ai.label)
    answer_id = store.save_answer(None, None, "ガクチカ", ES, 0)
    quote = "項目を8個から3個に減らしました。"
    es_ai.answers = [said("", (quote, "y"))]
    window = shell()
    window.show_page("answers")
    window.click(f'[data-key="answer-{answer_id}"]')
    es_ai.go.clear()
    window.click('[data-key="help-review"]')
    window.click('[data-key="help-stop"]')
    window.see("!document.querySelector('.help-wait')")
    es_ai.go.set()
    window.click('[data-key="help-review"]')
    window.see(f"document.querySelector('.help-quote')?.textContent === '{quote}'")
    window.click('[data-key="quote-0"]')
    window.see(
        "(() => { const f = document.getElementById('answer-text');"
        f" return f.value.slice(f.selectionStart, f.selectionEnd) === '{quote}'; }})()"
    )
    assert store.answer(answer_id).text == ES


def test_es_help_says_why_it_failed(shell, store, es_ai, monkeypatch):
    store.set_setting("es_ai", es_ai.label)
    answer_id = store.save_answer(None, None, "ガクチカ", ES, 0)
    es_ai.answers = [ai.AIError("AI không trả lời sau 180 giây."), {"x": 1}, {"x": 2}]
    window = shell()
    window.show_page("answers")
    window.click(f'[data-key="answer-{answer_id}"]')
    for reason in ("180 giây", "không đúng mẫu", "Credential Manager"):
        if reason == "Credential Manager":
            store.add(NAME, "", "")
            monkeypatch.setattr(ai_job, "secrets_of", lambda _account: None)
        window.click('[data-key="help-review"]')
        window.see(f"document.querySelector('.help .problem')?.textContent.includes('{reason}')")
    assert len(es_ai.prompts) == 3  # sai mẫu thì hỏi lại một lần, không có mật khẩu thì không gửi


def test_person_page(shell, store, wait):
    person.save(store, {"family": "見本", "birth": "2003"})
    window = shell()
    window.click('[data-key="nav-person"]')
    window.see("shown === 'person' && document.getElementById('person-family').value === '見本'")
    window.see("document.getElementById('person-birth-note').textContent.includes('2003-04-15')")

    def write(key, text):
        window.js(
            f"(() => {{ const f = document.getElementById('person-{key}');"
            f" f.value = {json.dumps(text)}; f.dispatchEvent(new Event('input')); }})(); 1"
        )

    write("birth", "2003-04-15")
    window.see("!document.getElementById('person-birth-note').hasAttribute('data-bad')")
    assert person.load(store)["birth"] == "2003-04-15"
    window.see("document.getElementById('person-state').textContent === 'Đã lưu'")
    window.js("document.getElementById('person-state').textContent = ''; 1")
    window.click('[data-key="person-save"]')
    window.see("document.querySelector('.toast').innerText.includes('Đã lưu hồ sơ')")
    window.see("document.getElementById('person-state').textContent === 'Đã lưu'")
    # Trang dài nhưng nút Lưu lúc nào cũng trong tầm mắt
    assert window.js(
        "(() => { const save = document.querySelector('[data-key=person-save]');"
        " return main.scrollHeight > main.clientHeight"
        " && save.getBoundingClientRect().bottom <= innerHeight })()"
    )
    window.click("#home-same")
    window.see("document.getElementById('person-home_zip').disabled")
    write("given", "花子")
    window.click('[data-key="nav-home"]')  # rời trang ngay sau khi gõ vẫn lưu
    window.see("shown === 'home' && store.person === null")
    assert person.load(store) == {
        "family": "見本",
        "given": "花子",
        "birth": "2003-04-15",
        "home_same": "1",
    }
    window.person.edit("x", "không có mục này")
    window.person.flush()
    assert "x" not in window.person.values


def test_register_page(shell, store, site, wait):
    store.add("架空", "", "")
    window = shell()
    window.click('[data-key="nav-register"]')
    window.see("shown === 'register' && !!document.querySelector('.banner')")

    def start(name, url):
        window.js(
            f"document.getElementById('register-name').value = {json.dumps(name)};"
            f"document.getElementById('register-url').value = {json.dumps(url)};"
            "document.querySelector('main form').requestSubmit(); 1"
        )

    problem = "document.getElementById('register-problem').textContent"
    for name, url, said in (
        ("", "https://example.com", "tên công ty"),
        ("架空", "https://example.com", "đã có trong app"),
        (NAME, "http://example.com", "https://"),
    ):
        start(name, url)
        window.see(f"{problem}.includes({json.dumps(said)})")
    assert len(store.accounts()) == 1

    account_id = store.add(NAME, f"{SITE}/basic", "")
    store.update(account_id, registering=True)
    window._refresh()
    window.click(f'[data-key="resume-{account_id}"]')
    window.see("shown === 'web' && store.web.opened && !document.querySelector('.regbar').hidden")
    done = []
    window._finish_registering = done.append
    window.click('[data-key="web-finish"]')
    wait(lambda: done)
    assert done == [account_id]


def test_mypage_can_be_closed(shell, store, monkeypatch):
    """Tắt là đóng hẳn trang web, về trang chi tiết. Đang đăng ký dở thì hỏi trước."""
    account_id = store.add(NAME, f"{SITE}/home_after_login", "")
    window = shell()
    window.open_account(account_id)
    window.wait(lambda: not window.slot.isHidden(), what="trang mypage hiện ra")
    session = window._sessions[account_id]
    window.click('[data-key="web-close"]')
    window.see("shown === 'company'")
    assert session.closed and not window._sessions
    assert window.slot.isHidden() and window._current is None

    store.update(account_id, registering=True)
    window.open_account(account_id)
    window.see("shown === 'web' && store.web.opened")
    asked, buttons = [], QMessageBox.StandardButton
    for answer in (buttons.No, buttons.Yes):
        monkeypatch.setattr(
            QMessageBox, "question", lambda *args, answer=answer: asked.append(args[-1]) or answer
        )
        window._on_web("close", 0, 0)
        assert bool(window._sessions) == (answer == buttons.No)
    assert len(asked) == 2


def test_home_leaves_news_to_the_company_column(shell, store):
    account_id = store.add(NAME, f"{SITE}/basic", "")
    store.record_top_page(account_id, "ようこそ")
    store.record_top_page(account_id, "ようこそ\ndummy tin mới")
    window = shell()
    window.see("shown === 'home' && store.list.rows.length === 1")
    assert "dummy tin mới" not in window.js("document.querySelector('main').innerText")
    assert window.js("store.home.urgent.length") == 0
    assert window.js("store.list.rows[0].mark") == "news"


def test_wheel_scrolls_smoothly(shell):
    """Bộ nghe con lăn không passive bắt mọi cú cuộn chờ JavaScript, nên cuộn giựt."""
    settings = shell().shell.page().settings()
    assert settings.testAttribute(QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled)
    code = "".join(p.read_text(encoding="utf-8") for p in INDEX.parent.glob("*.js"))
    assert "wheel" not in code


def test_dark_mode_follows_the_app(shell, qapp):
    window = shell()
    for mode in ("dark", "light"):
        theme.choose(qapp, mode)
        window.see(f"document.documentElement.dataset.mode === '{mode}'")
        paper = shell_palette.tokens()[mode == "dark"]["paper"]
        drawn = window.js(
            "(() => { const c = document.createElement('canvas').getContext('2d');"
            " c.fillStyle = getComputedStyle(document.body).backgroundColor;"
            " c.fillRect(0, 0, 1, 1);"
            " return [...c.getImageData(0, 0, 1, 1).data].slice(0, 3).join() })()"
        )
        # Màu Qt tự đổi từ OKLCH phải khớp với màu trình duyệt vẽ
        wanted = [int(paper[i : i + 2], 16) for i in (1, 3, 5)]
        assert max(abs(int(d) - w) for d, w in zip(drawn.split(","), wanted, strict=True)) <= 1


@pytest.mark.parametrize("mode", [0, 1], ids=["light", "dark"])
def test_shell_palette_is_complete_and_readable(mode, monkeypatch):
    colors = shell_palette.palettes()[mode]
    assert colors.keys() == theme.LIGHT.keys()
    monkeypatch.setattr(theme, "LIGHT", colors)
    test_theme.test_text_is_readable("LIGHT")  # cùng mức tương phản với giao diện cũ


def test_design_numbers_stay_in_tokens():
    """Màu và thời gian chỉ khai trong tokens.css; không animation nào quá 300 ms, trừ vòng chờ."""
    tokens = shell_palette.TOKENS.read_text(encoding="utf-8")
    times = dict(re.findall(r"--(dur-[\w-]+|stagger):\s*(\d+)ms", tokens))
    assert {k for k, v in times.items() if int(v) > 300} == {"dur-shimmer"}
    for name in ("shell.css", "base.css"):
        css = (INDEX.parent / name).read_text(encoding="utf-8")
        css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        assert (
            re.findall(r"#[0-9a-f]{3,8}\b(?=[^{}]*;)|\b(?:rgb|hsl|oklch)\(|\b\d+m?s\b", css) == []
        )
        assert "transition: all" not in css


def test_screen_never_waits_for_a_missing_frame(shell, store):
    """Hiệu ứng chuyển cảnh chờ khung hình không tới thì trang trống mấy giây."""
    window = shell()
    assert window.js(
        "(() => { const old = [...main.childNodes]; let ran = false; main.replaceChildren();"
        "change('page', () => { ran = true; }); main.replaceChildren(...old); return ran; })()"
    )
    window.js(
        "document.startViewTransition = (apply) => {"  # trình duyệt không có khung hình nào
        "let end; const finished = new Promise((r) => { end = r; });"
        "return { ready: finished, finished, skipTransition() { apply(); end(); } }; }; 1"
    )
    window.show_page("settings")
    window.wait(lambda: window.js("shown === 'settings' && moving === 0"), 3)


# --- AI làm trên trang ---
@pytest.fixture
def acting(shell, store, site, monkeypatch):
    """Vỏ mới, một công ty, và AI giả trả lời lần lượt các câu cho sẵn."""
    from shuukatsu.ui import page_agent

    site.html["/top"] = (
        '<a href="/next">説明会一覧</a>'
        '<form action="/reserve" method="post"><button>予約する</button></form>'
    )
    site.html["/next"] = site.html["/top"]

    def acting(*replies):
        prompts, left = [], list(replies)

        class FakeAI:
            def ask(self, prompt, _runner):
                prompts.append(prompt)
                return left.pop(0)

        monkeypatch.setattr(page_agent, "chosen_provider", lambda _store: FakeAI())
        account_id = store.add(NAME, f"{SITE}/top", "")
        window = shell()
        window.prompts, window.account_id = prompts, account_id
        window.show_company(account_id)
        window.see("shown === 'company'")
        return window

    return acting


def tell_ai(window, text):
    window.click('input[name="ask-mode"][value="act"]')
    window.see(
        "document.querySelector('.ask-mode + .quiet')?.textContent.includes('hỏi bạn trước')"
    )
    window.js(f"document.getElementById('ask').value = {json.dumps(text)}")
    window.click('[data-key="send"]')


PRESS = '{"dang": "viec", "viec": [{"lam": "bam", "so": %d}], "noi_dung": ""}'


def test_ai_acts_from_the_company_page(acting, store, site):
    window = acting(PRESS % 1, PRESS % 2, '{"dang": "xong", "noi_dung": "Đã đặt **xong**"}')
    tell_ai(window, "đặt lịch đi")
    window.see("!!document.querySelector('.permit')", "AI xin phép")
    assert window._page == "web"  # tự mở mypage để người dùng thấy AI làm gì
    assert "予約する" in window.js("document.querySelector('.permit').textContent")
    assert "/next" in site.gets and site.posts == []
    window.click('[data-key="permit-yes"]')
    window.see("document.querySelector('.bubble[data-role=ai] strong')?.textContent === 'xong'")
    assert [path for path, _ in site.posts] == ["/reserve"]
    chat = store.chat(store.chats(window.account_id)[0].id)
    assert [role for role, *_ in chat.messages] == ["user", "step", "step", "ai"]
    assert "đặt lịch đi" in window.prompts[0]


def test_ai_stops_when_the_user_says_no_or_leaves(acting, store, site, settle):
    window = acting(PRESS % 2, PRESS % 2)
    tell_ai(window, "đặt lịch đi")
    window.click('[data-key="permit-no"]')
    window.see("!store.chat.busy && !document.querySelector('.permit')")
    tell_ai(window, "đặt lịch đi")
    window.see("!!document.querySelector('.permit')")
    assert window._open_for_update(window.account_id)[0] is None  # không giành trang với cập nhật
    window.show_page("dashboard")
    window.wait(lambda: not window.ai.busy())
    settle(0.5)
    assert site.posts == []
    assert store.chat(store.chats(window.account_id)[0].id).messages[-1][0] == "note"


def test_permit_opens_a_closed_panel(acting):
    window = acting(PRESS % 2)
    tell_ai(window, "đặt lịch đi")
    window.set_chat(False)
    window.see("!!document.querySelector('.permit') && !document.getElementById('chat').hidden")


def test_company_column_can_be_resized(shell, store):
    store.add(NAME, f"{SITE}/top", "")
    window = shell()
    width = "document.getElementById('side').offsetWidth"
    press = (
        "document.getElementById('side-grip').dispatchEvent("
        "new KeyboardEvent('keydown', {key: '%s', cancelable: true}))"
    )
    assert window.js(width) == 264
    window.js(press % "ArrowRight" + "; 1")
    window.see(f"{width} === 288")
    window.wait(lambda: store.get_setting("side_width") == "288")
    grip = "document.getElementById('side-grip')"
    window.js(
        f"{grip}.dispatchEvent(new PointerEvent('pointerdown', {{clientX: 288, pointerId: 1}}));"
        f"{grip}.dispatchEvent(new PointerEvent('pointermove', {{clientX: 2000, pointerId: 1}}));"
        f"{grip}.dispatchEvent(new PointerEvent('lostpointercapture', {{pointerId: 1}})); 1"
    )
    window.see(f"{width} === 480")
    window.wait(lambda: store.get_setting("side_width") == "480")
    window.js(f"{grip}.dispatchEvent(new MouseEvent('dblclick')); 1")
    window.see(f"{width} === 264")
    window.bridge.call("sideWidth", "[9000]")
    window.wait(lambda: store.get_setting("side_width") == "480")


def test_progress_reaches_the_shell_in_batches(shell, store, monkeypatch, wait):
    """Mỗi lần tính dữ liệu là chặn luồng vẽ, nên việc tự chạy gộp lại."""
    window, sent = shell(), []
    monkeypatch.setattr(window, "_push_data", lambda: sent.append(time.monotonic()))
    end = time.monotonic() + 0.55
    while time.monotonic() < end:  # báo liên tục, không được đếm lại từ đầu
        window.updater.changed.emit()
        QApplication.processEvents()
    assert 3 <= len(sent) <= 6
    assert min(b - a for a, b in itertools.pairwise(sent)) > 0.08
    sent.clear()
    window.updater.changed.emit()
    window._refresh()  # đã gồm thay đổi đang chờ, không gửi thêm lần nữa
    wait(lambda: not window._soon.isActive())
    assert len(sent) == 1


def test_running_rows_keep_their_animation(shell, store):
    """Một công ty đổi trạng thái thì các dòng khác giữ nguyên, vệt sáng không chạy lại."""
    store.add(NAME, f"{SITE}/basic", "")
    window = shell()

    def push(home, *states):
        rows = [
            {"id": i, "company": "dummy", "state": s, "text": s, "quiet": False}
            for i, s in enumerate(states)
        ]
        run = {"running": True, "status": "", "done": 0, "total": 3, "rows": rows}
        window.js(f"store.update = {json.dumps(run)}; RECEIVE.update(); 1")
        if home:
            window.js("RECEIVE.home(); 1")

    push(False, "opening", "waiting", "waiting")
    window.js(
        "var kept = document.querySelector('[data-item=run-2-waiting]'), cut = 0;"
        "new MutationObserver((all) => all.forEach((m) => m.removedNodes.forEach("
        "(node) => { cut += node.contains(kept); })))"
        ".observe(main, {childList: true, subtree: true}); 1"
    )
    push(True, "asking", "opening", "waiting")
    assert window.js("document.querySelector('[data-item=run-2-waiting]') === kept && cut === 0")
    states = "[...document.querySelectorAll('.step')].map((s) => s.dataset.state).sort().join()"
    assert window.js(states) == "asking,opening,waiting"


def test_content_glides_when_a_column_opens(shell, store):
    """Nội dung trượt từ đúng chỗ cũ tới chỗ mới, và hiệu ứng không dính lại cho lần sau."""
    store.add(NAME, f"{SITE}/basic", "")
    window = shell()
    window.show_page("dashboard")
    window.see("shown === 'dashboard' && moving === 0")
    window.js(
        "var seen = [], real = glide;"
        "glide = (from, to) => { real(from, to); seen.push([from, to, glides.map((one) =>"
        " [one.effect.pseudoElement, one.effect.getKeyframes()[0].translate])]); }; 1"
    )
    window.click("#chat-toggle")
    window.see("seen.length === 1 && moving === 0 && glides.length === 0")
    window.click("#side-toggle")
    window.see("seen.length === 2 && moving === 0 && glides.length === 0")
    chat, side = json.loads(window.js("JSON.stringify(seen)"))
    assert chat[0]["chat"] > 0 and chat[1]["chat"] == 0
    for before, after, effects in (chat, side):
        starts = {name: float(x[:-2]) for name, x in effects if x and x.endswith("px")}
        moved = (
            starts.get("::view-transition-group(main)", 0) + starts["::view-transition-new(main)"]
        )
        assert abs(after["inner"] + moved - before["inner"]) < 1


def test_mypage_glides_with_the_shell(shell, store):
    account_id = store.add(NAME, f"{SITE}/home_after_login", "")
    window = shell()
    window.open_account(account_id)
    window.wait(lambda: not window.slot.isHidden(), what="trang mypage hiện ra")
    window.see("shown === 'web' && moving === 0")
    start, frames, sizes = window.slot.geometry(), [], []

    class Watch(QObject):
        def eventFilter(self, thing, event):
            if event.type() in (QEvent.Type.Resize, QEvent.Type.Move) and thing is window.slot:
                frames.append(window.slot.geometry())
            if event.type() == QEvent.Type.Resize and thing is window.stack:
                sizes.append(window.stack.width())
            return False

    watch = Watch()
    window.slot.installEventFilter(watch)
    window.stack.installEventFilter(watch)
    for change in (lambda: window.set_chat(False), lambda: window.click("#side-toggle")):
        frames.clear(), sizes.clear()
        change()
        window.wait(lambda: frames and not window._glide.running(), what="trượt xong")
        window.see("moving === 0")
        assert len({(f.x(), f.width()) for f in frames}) > 3  # đi qua các chỗ ở giữa
        assert len(set(sizes)) == 1  # trang web chỉ dàn lại một lần
        assert window.stack.width() == window.slot.width() > start.width()


def test_warm_up_leaves_nothing_behind(shell):
    """Hình vẽ thử nằm ngoài cửa sổ, không bấm hay Tab vào được, và tự biến mất."""
    window = shell()
    window.see("!warmed || !document.querySelector('.warm:not([inert])')")
    window.see("warmed && !document.querySelector('.warm')")


def test_scrollbars_do_not_slow_down_screen_changes():
    """`::-webkit-scrollbar` làm mỗi lần chuyển cảnh tính lại style của mọi phần tử."""
    for path in INDEX.parent.glob("*.css"):
        css = re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S)
        assert "::-webkit-scrollbar" not in css


def test_first_run_has_three_steps(shell, store, wait, monkeypatch):
    monkeypatch.setattr(ai_job, "make_provider", lambda *_: FakeAI())
    window = shell()
    assert window.js("document.querySelectorAll('.pref').length") == 3
    # Chỉ trong #main: lúc rảnh vỏ vẽ thử vài nút ngoài mép cửa sổ
    assert window.js("document.querySelectorAll('#main .btn-main').length") == 1
    window.click('[data-key="setup-ai"]')
    window.see("!!document.querySelector('.pref-note[data-tone=good]')")

    # Có công ty rồi thì các bước vẫn còn, tới khi người dùng bấm Xong
    account_id = store.add(NAME, f"{SITE}/basic", LOGIN_ID)
    window._refresh()
    window.see("!!document.querySelector('.head') && !!document.getElementById('setup-title')")
    window.see(f"!!document.querySelector('[data-key=password-{account_id}]')")
    vault.set_password(account_id, SECRET)
    window._refresh()
    window.see(f"!document.querySelector('[data-key=password-{account_id}]')")
    window.click('[data-key="setup-done"]')
    window.see("!document.getElementById('setup-title')")
    assert store.get_setting("setup") == "done"
    raw = "".join(raw for _name, raw in window.payloads)
    assert LOGIN_ID not in raw and SECRET not in raw


def test_unsure_dates_are_marked(shell, store):
    """Ngày AI đưa ra mà không khớp với trang thì vẫn hiện, kèm lý do."""
    account_id = store.add(NAME, "", "")
    raw = {
        "su_kien": [
            {"loai": "deadline", "ngay": SOON, "viec": "Nộp ES", "goc": "ない文", "khoi": "ri"},
            {"loai": "event", "ngay": LATER, "viec": "Buổi giới thiệu", "goc": "x", "khoi": "bun"},
        ],
        "canh_bao": ["trang có câu lạ"],
    }
    ai_job.save_summary(store, account_id, "t", "AI giả", json.dumps(raw), {"t1": "t\nx"})
    window = shell()
    window.see("document.querySelector('.need .event-doubt')?.innerText.includes('Chưa chắc')")
    window.show_company(account_id)
    window.see("document.querySelectorAll('#main .event-doubt').length === 2")
    window.see("document.querySelector('.summary')?.innerText.includes('trang có câu lạ') === true")
    # Bản tóm tắt giữ việc của cả hai khối, lúc hiện mới lọc
    window.see("document.querySelector('.summary')?.innerText.includes('Buổi giới thiệu') === true")
    store.set_setting("view_track", "ri")
    window._refresh()
    window.see(
        "document.querySelector('.summary')?.innerText.includes('Buổi giới thiệu') === false"
    )
