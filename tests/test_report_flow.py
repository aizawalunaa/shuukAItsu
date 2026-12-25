"""Chẩn đoán trong app thật: các bước tự ghi lại, và luồng báo lỗi trong vỏ. Site là fixture."""

import json
from dataclasses import replace
from urllib.parse import parse_qs, urlsplit

import pytest
from conftest import AXOL, LOGIN_ID, SECRET, SITE
from PySide6.QtWidgets import QApplication
from test_bridge import NAME, shell  # noqa: F401 (fixture)
from test_update_browser import add, fake_ai, update_all  # noqa: F401 (fixture)

from shuukatsu import adapters, diagnostics, report
from shuukatsu.diagnostics import Code, Step, System
from shuukatsu.ui import export

FORM = "#form-box[open] "


@pytest.fixture
def on(data):
    diagnostics.turn(True)


@pytest.fixture
def opened(monkeypatch):
    """Trình duyệt giả: chỉ ghi lại địa chỉ app định mở."""

    class Browser:
        works = True
        urls: list[str] = []

        @classmethod
        def openUrl(cls, url):
            cls.urls.append(bytes(url.toEncoded()).decode("ascii"))
            return cls.works

    monkeypatch.setattr(export, "QDesktopServices", Browser)
    return Browser


def codes() -> set[tuple]:
    return {(e.system, e.step, e.code) for e in diagnostics.events()}


def tally(step: Step, system: System = System.GENERIC):
    found = diagnostics.totals().get((system, step), diagnostics.Tally())
    return found.ok, found.failed


# --- các bước tự ghi ---
def test_update_all_records_each_step(on, window, store, site, wait, fake_ai, add):  # noqa: F811
    add("dummy tốt", f"{SITE}/basic")
    add("dummy captcha", f"{SITE}/captcha")
    update_all(window, store, wait)
    assert tally(Step.LOGIN) == (1, 1) and tally(Step.OPEN_PAGE)[0] == 1
    assert tally(Step.AI_SUMMARY) == (1, 0) and tally(Step.READ_MAIL) == (0, 1)
    assert codes() == {
        (System.GENERIC, Step.LOGIN, Code.CAPTCHA),
        (System.GENERIC, Step.READ_MAIL, Code.MAILBOX_NOT_FOUND),
    }


def test_rejected_login_is_recorded(on, open_site, site, wait):
    site.after_post = "basic"
    open_site(f"{SITE}/basic")
    wait(lambda: codes(), what="ghi lại lần đăng nhập hỏng")
    assert codes() == {(System.GENERIC, Step.LOGIN, Code.LOGIN_REJECTED)}
    assert diagnostics.events()[0].retries == 1


def test_nothing_is_recorded_when_off(data, open_site, site, wait):
    session = open_site(f"{SITE}/basic")
    wait(session.at_top)
    assert not (data / "logs").exists() and not (data / "diagnostics.json").exists()


# --- hỏi khi mở app ---
def test_consent_is_asked_at_first_start(shell, data):  # noqa: F811
    diagnostics.begin(sudden_end=False)
    window = shell()
    window.see(f"!!document.querySelector('{FORM}.points')")
    assert window.js("document.activeElement.dataset.key") == "form-cancel"  # Enter là không bật
    assert not diagnostics.is_on()
    window.click(FORM + '[data-key="form-save"]')
    window.wait(diagnostics.is_on)


def test_closing_the_question_keeps_it_off(shell, data):  # noqa: F811
    diagnostics.begin(sudden_end=False)
    window = shell()
    window.click(FORM + '[data-key="form-cancel"]')
    window.see("!document.getElementById('form-box').open")
    assert not diagnostics.is_on()
    diagnostics.begin(sudden_end=False)
    assert diagnostics.take_question() == ""


def test_crash_question_leads_to_the_preview(shell, on, opened, store, site):  # noqa: F811
    store.add(NAME, f"{SITE}/basic", LOGIN_ID)
    diagnostics.begin(sudden_end=True)
    window = shell()
    window.see(f"!!document.querySelector('{FORM}')")
    assert "report-body" not in window.js("document.getElementById('form-box').innerHTML")
    window.click(FORM + '[data-key="form-save"]')
    window.see("!!document.getElementById('report-body')")
    assert window._covered  # khung đang mở thì mypage không được nằm đè lên
    assert "sudden_end" in window.js("document.getElementById('report-body').value")
    window.click(FORM + '[data-key="form-cancel"]')
    window.wait(lambda: not window._covered)
    assert opened.urls == []


# --- trang Cài đặt ---
def test_settings_switch_view_and_clear(shell, data):  # noqa: F811
    window = shell()
    window.show_page("settings")
    window.click('[data-key="diagnostics-on"]')
    window.wait(diagnostics.is_on)
    diagnostics.failed(System.AXOL, Step.LOGIN, Code.LOGIN_FORM_NOT_FOUND, seconds=1)
    window.click('[data-key="view-log"]')
    window.see(f"document.querySelector('{FORM}pre')?.textContent.includes('login_form_not_found')")
    window.click(FORM + '[data-key="form-cancel"]')
    window.click('[data-key="clear-log"]')
    window.wait(lambda: list((data / "logs").iterdir()) == [])
    window.click('[data-key="diagnostics-off"]')
    window.wait(lambda: not diagnostics.is_on())


# --- từ một adapter hỏng tới trang issue ---
def test_broken_adapter_shows_in_the_preview(
    shell,  # noqa: F811
    on,
    opened,
    store,
    site,
    add,  # noqa: F811
    monkeypatch,
):
    broken = replace(adapters.AXOL, password_selector='input[name="renamed"]')
    monkeypatch.setattr(adapters, "ADAPTERS", (broken, adapters.IWEB, adapters.SNAR))
    account = add(NAME, AXOL)
    window = shell()
    window.open_account(account)
    window.wait(lambda: codes(), what="ghi lại adapter hỏng")
    assert codes() == {(System.AXOL, Step.LOGIN, Code.LOGIN_FORM_NOT_FOUND)}
    assert site.posts == []

    window.show_page("settings")
    window.click('[data-key="report-bug"]')
    window.see("!!document.getElementById('report-body')")
    title = window.js("document.getElementById('report-title').value")
    body = window.js("document.getElementById('report-body').value")
    notice = window.js("document.querySelector('#form-box .public').textContent")
    assert title == "Bug: axol / login / login_form_not_found" and "công khai" in notice
    assert "error: axol / login / login_form_not_found" in body
    for private in (NAME, "サンプル", "sample", "axol.jp", "http", LOGIN_ID, "dummy", SECRET):
        assert private not in title + body, private

    # Người dùng sửa thế nào thì mở đúng như thế
    edited = body + "\n日本語 & #1\n"
    window.js(f"document.getElementById('report-body').value = {json.dumps(edited)}")
    assert opened.urls == []
    window.click(FORM + '[data-key="form-save"]')
    window.wait(lambda: opened.urls)
    [url] = opened.urls
    assert url == report.issue_url(title, edited)[0]
    asked = parse_qs(urlsplit(url).query)
    assert asked == {"template": [report.TEMPLATE], "title": [title], "diagnostics": [edited]}


def test_long_report_goes_to_the_clipboard(shell, on, opened):  # noqa: F811
    window = shell()
    QApplication.clipboard().clear()
    window._send_report("Bug", "dummy " * 3000)
    assert len(opened.urls) == 1 and len(opened.urls[0]) <= report.MAX_URL
    assert QApplication.clipboard().text() == "dummy " * 3000
    window.see("document.getElementById('toast').textContent.includes('clipboard')")


def test_browser_that_does_not_open(shell, on, opened):  # noqa: F811
    window = shell()
    opened.works = False
    window._send_report("Bug", "dummy")
    assert QApplication.clipboard().text() == "dummy"
    window.see("document.getElementById('toast').textContent.includes('trình duyệt')")


@pytest.mark.parametrize("is_on", [True, False])
def test_error_notice_offers_a_report_only_when_on(shell, opened, is_on):  # noqa: F811
    diagnostics.turn(is_on)
    window = shell()
    window._show_crash("ValueError, dummy.py dòng 1")
    window.see("!document.getElementById('toast').hidden")
    assert window.js("!!document.querySelector('#toast [data-key=undo]')") is is_on
    if is_on:
        window.click("#toast [data-key=undo]")
        window.see("!!document.getElementById('report-body')")
