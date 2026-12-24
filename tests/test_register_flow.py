"""Đăng ký mới trong app: từ dán link tới khi thành một tài khoản bình thường."""

import json
import time
from pathlib import Path

import pytest
from conftest import LOGIN_ID, SECRET, SITE
from test_person import PERSON

from shuukatsu import person, scan, vault

FORMS = Path(__file__).parent / "fixtures" / "register"


def html(name):
    return (FORMS / f"{name}.html").read_text(encoding="utf-8")


@pytest.fixture
def start(window, store, site, wait):
    """Bắt đầu đăng ký từ trang Đăng ký mới, chờ trang đầu tải xong."""

    def start(path, who=PERSON):
        if who:
            person.save(store, who)
        window.show_page("register")
        window.register.name.setText("dummy 電機")
        window.register.url.setText(f"{SITE}{path}")
        window.register._start()
        session = window._current
        wait(lambda: session.is_ready, what="trang đăng ký mở xong")
        return session

    return start


def test_from_link_to_account(window, start, store, site, wait, settle, monkeypatch):
    from shuukatsu.ui import accounts

    site.html["/entry"] = html("table")
    site.html["/confirm"] = html("divs")  # bước hai của form
    session = start("/entry")
    account = store.account(session.account_id)
    assert account.registering and not window.register_bar.isHidden()
    wait(lambda: scan.count_forms(account.id) == 1)  # tự lưu mẫu, không cần bấm
    wait(lambda: "1 mẫu" in window.register_bar.label.text())
    settle(0.4)
    assert site.posts == []

    session.view.page().runJavaScript("document.querySelector('[name=next]').click()", 0)
    wait(lambda: scan.count_forms(account.id) == 2, what="lưu mẫu bước hai")

    class Dialog:
        def __init__(self, _parent, _store, account, url):
            assert url == f"{SITE}/entry"
            self.password = type("P", (), {"text": lambda _self: SECRET})()

        def exec(self):
            return True

        def fields(self):
            return {"name": "dummy 電機", "url": f"{SITE}/basic", "login_id": LOGIN_ID, "note": ""}

    monkeypatch.setattr(accounts, "RegisteredDialog", Dialog)
    before = len(site.posts)
    window.register_bar.finish.emit()
    assert not store.account(account.id).registering
    assert vault.get_password(account.id) == SECRET
    assert window.register_bar.isHidden()
    wait(lambda: window._current.flow.logged_in, what="tự đăng nhập bằng tài khoản vừa tạo")
    assert len(site.posts) == before + 1


def test_login_page_is_left_alone_while_registering(start, store, site, wait, settle):
    session = start("/basic")
    vault.set_password(session.account_id, SECRET)
    store.update(session.account_id, login_id=LOGIN_ID)
    session.view.reload()
    settle(0.3)
    wait(lambda: "新規登録" in session.last_message)
    settle()
    assert site.posts == []
    assert session.login_url == f"{SITE}/basic"
    assert store.account(session.account_id).login_fails == 0


STEPS = {"/2": "iweb_school_list", "/3": "iweb_faculty", "/4": "iweb_department"}


@pytest.fixture
def go(start, site, wait, settle):
    """Đi qua trang đầu của form i-web rồi tới một trang chỉ có một câu hỏi."""

    def go(path, who=PERSON):
        site.html["/entry"] = html("iweb")
        for step, name in STEPS.items():
            site.html[step] = html(name)
        session = start("/entry", who)
        wait(lambda: "viền xanh" in session.last_message, what="điền trang đầu")
        session.last_message = ""  # câu báo của trang trước không tính
        session.view.page().runJavaScript(f"location.href = '{path}'", 0)
        wait(lambda: session.view.url().path() == path and session.last_message)
        settle(0.4)
        return session

    return go


def chosen(session, wait):
    got = []
    script = "[...document.querySelectorAll('input:checked')].map((e) => e.value).join()"
    session.view.page().runJavaScript(script, 0, got.append)
    wait(lambda: got)
    return got[0]


@pytest.mark.parametrize(
    ("path", "mine", "expected"),
    [
        ("/2", {}, "見本大学"),
        ("/2", {"school": "見本大学大学院"}, "見本大学"),
        ("/3", {}, "工学研究科"),
        ("/3", {"faculty": "大学院工学研究科 情報専攻"}, "工学研究科"),
        ("/4", {}, "情報専攻"),
        ("/4", {"department": "情報"}, "情報専攻"),
        ("/3", {"faculty": "医学系研究科"}, "医学系研究科"),  # có sẵn mà đúng thì giữ
    ],
)
def test_choice_made_by_the_site_is_replaced(go, site, wait, path, mine, expected):
    """Lỗi thật: i-web chọn sẵn dòng đầu, app tưởng người dùng đã chọn nên để nguyên khoa sai."""
    session = go(path, {**PERSON, **mine})
    assert chosen(session, wait) == expected
    assert "Đã điền 1 ô" in session.last_message
    assert site.posts == []


def test_choice_made_by_the_site_is_flagged_when_unsure(go, wait, settle):
    session = go("/3", {**PERSON, "faculty": "見本研究科"})
    assert chosen(session, wait) == "医学系研究科"  # app không đoán hộ
    assert "Site tự chọn sẵn 医学系研究科" in session.last_message


GRADUATE = {
    **PERSON, "school_kana": "ミホンダイガク", "school_pref": "東京都", "entrance": "2026-04",
    "prev_school_type": "大学", "prev_school": "見本中央大学", "prev_school_kana": "ダミー",
    "prev_school_pref": "北海道", "prev_faculty": "工学部",
    "prev_department": "見本工学科 サンプルコース",
    "prev_entrance": "2020-04", "prev_graduation": "2024-03",
}  # fmt: skip
ROUNDS = [
    ("iweb_school", {"gkbn": "大学院（修士）", "gon": "み", "dken": "東京都"}),
    ("iweb_school_list", {"daicd": "見本大学"}),
    ("iweb_faculty", {"gkbcd": "工学研究科"}),
    ("iweb_department", {"gkacd": "情報専攻"}),
    ("iweb_past_school", {"gkbn": "大学", "gon": "た", "dken": "北海道"}),
    ("iweb_school_list", {"daicd": "見本中央大学"}),  # trang y hệt lượt trước
    ("iweb_past_faculty", {"gkbcd": "工学部"}),
    ("iweb_past_department", {
        "gkkcd": "見本工学科　サンプルコース",
        "sgnyear": "2020", "sgnmonth": "04", "sgsyear": "2024", "sgsmonth": "03",
    }),
]  # fmt: skip
ANSWERS = """JSON.stringify(Object.fromEntries(
  [...document.querySelectorAll('input[type=radio]:checked, select')]
  .map((e) => [e.name, e.value])))"""


def answers(session, wait):
    got = []
    session.view.page().runJavaScript(ANSWERS, 0, got.append)
    wait(lambda: got)
    return json.loads(got[0])


def walk(session, site, wait, settle, rounds):
    for number, (name, expected) in enumerate(rounds):
        path = f"/step{number}"
        site.html[path] = html(name)
        session.view.page().runJavaScript(f"location.href = '{path}'", 0)
        wait(
            lambda path=path: session.view.url().path() == path and session.last_message, what=path
        )
        end = time.monotonic() + 4
        while answers(session, wait) != expected and time.monotonic() < end:
            settle(0.1)
        assert answers(session, wait) == expected, name


def test_graduate_is_asked_about_two_schools(start, site, wait, settle):
    """Lỗi thật: 出身大学 bị điền bằng năm nhập học của 大学院."""
    site.html["/entry"] = html("iweb")
    session = start("/entry", GRADUATE)
    wait(lambda: "viền xanh" in session.last_message)
    walk(session, site, wait, settle, ROUNDS)
    assert site.posts == []


def test_missing_former_school_is_named_and_left_blank(start, site, wait, settle):
    site.html["/entry"] = html("iweb")
    session = start("/entry", {**PERSON, "entrance": "2026-04"})
    wait(lambda: "viền xanh" in session.last_message)
    blank = {"sgnyear": "", "sgnmonth": "", "sgsyear": "", "sgsmonth": ""}
    walk(session, site, wait, settle, [("iweb_past_department", {"gkkcd": "機械工学科", **blank})])
    named = "出身大学 (学科・専攻, 入学年月, 卒業年月)"
    wait(lambda: named in session.last_message)


def test_former_school_of_an_undergraduate_is_the_current_one(start, site, wait, settle):
    who = {**GRADUATE, "school_type": "大学", "faculty": "工学部", "department": "情報工学科"}
    site.html["/entry"] = html("iweb")
    session = start("/entry", {**who, "graduation": "2026-03", "entrance": "2022-04"})
    wait(lambda: "viền xanh" in session.last_message)
    dates = {"sgnyear": "2022", "sgnmonth": "04", "sgsyear": "2026", "sgsmonth": "03"}
    walk(session, site, wait, settle, [("iweb_past_department", {"gkkcd": "情報工学科", **dates})])


def test_choice_of_the_user_is_kept(go, wait, settle):
    session = go("/3")
    session.view.page().runJavaScript(
        "document.querySelectorAll('input[type=radio]')[4].click()", 0
    )
    settle(0.2)
    session.fill_person()
    settle(0.4)
    assert chosen(session, wait) == "その他文系研究科"


def test_form_the_app_does_not_know_is_sampled_too(start, site, wait):
    site.html["/entry"] = "".join(f"<p>謎の項目<input name=a{i}></p>" for i in range(3))
    session = start("/entry")
    wait(lambda: scan.count_forms(session.account_id) == 1)


def test_page_checks_input_and_lists_unfinished(window, start, store, site):
    page = window.register
    window.show_page("register")
    assert not page.no_person.isHidden()
    store.add("dummy cũ", SITE)
    for name, url, problem in (
        ("", SITE, "tên công ty"),
        ("dummy cũ", SITE, "đã có trong app"),
        ("dummy mới", "http://mypage.example.jp", "https://"),
    ):
        page.name.setText(name)
        page.url.setText(url)
        page._start()
        assert problem in page.problem.text()
    site.html["/entry"] = html("flat")
    session = start("/entry")
    window.show_page("register")
    assert page.no_person.isHidden() and page._list.count() == 1
    page.resume.emit(session.account_id)
    assert window._current is session  # mở tiếp đúng trang đang dở


def test_unfinished_form_is_not_closed_or_updated(window, start, store, site):
    from shuukatsu.ui import main_window

    site.html["/entry"] = html("flat")
    session = start("/entry")
    for i in range(main_window.MAX_OPEN + 1):
        window.open_account(store.add(f"dummy {i}", f"{SITE}/home_after_login"))
    assert not session.closed and len(window._sessions) == main_window.MAX_OPEN
    window.updater._open = lambda account_id: (None, "")
    window.updater.start()
    assert window.updater.outcomes
    assert session.account_id not in [o.account_id for o in window.updater.outcomes]


def test_registered_dialog_needs_everything(window, store, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    from shuukatsu.ui.dialogs import RegisteredDialog

    warned = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warned.append(args[-1]))
    account = store.account(store.add("dummy", f"{SITE}/entry"))
    dialog = RegisteredDialog(window, store, account, f"{SITE}/login")
    dialog.accept()
    assert warned and not dialog.result()
    dialog.login_id.setText(LOGIN_ID)
    dialog.password.setText(SECRET)
    dialog.accept()
    assert dialog.result() and dialog.fields()["url"] == f"{SITE}/login"


SURVEY = {**PERSON, "campus": "見本キャンパス", "hs_name": "見本高等学校"}
ON_LOAD = {
    "yên tĩnh": "",
    "ảnh treo mãi": "<img src='/hang'>",
    "đổi địa chỉ": "<script>addEventListener('load', () => "
    "setTimeout(() => location.hash = 'a', 0))</script>",
    "đổi địa chỉ sớm": "<script>history.replaceState(0, '', '/other')</script>",
    "gửi form vào khung ẩn": "<iframe name=box hidden></iframe>"
    "<form name=form3 action=/box target=box>"
    "</form><script>document.form3.submit()</script>",
    "gửi form ra cửa sổ mới": "<form name=form3 action=/box target=_blank></form>"
    "<script>document.form3.submit()</script>",
    "dừng tải": "<img src='/hang'><script>setTimeout(() => stop(), 200)</script>",
    "form hiện ra sau": "<script>const box = document.forms[0]; box.remove();"
    "setTimeout(() => document.body.append(box), 700)</script>",
}


@pytest.mark.parametrize("trick", ON_LOAD)
def test_survey_is_filled_however_the_page_loads(start, site, wait, settle, trick):
    """Lỗi thật: trang アンケート của i-web mở ra mà app im lặng, không viền ô nào."""
    site.html["/entry"] = html("iweb")
    site.html["/box"] = "<p>お知らせ</p>"
    site.html["/hang"] = lambda _fields: time.sleep(12) or "x"  # ảnh không bao giờ tới kịp
    site.html["/survey"] = html("iweb_survey").replace("</html>", ON_LOAD[trick] + "</html>")
    session = start("/entry", SURVEY)
    wait(lambda: "viền xanh" in session.last_message)
    session.view.page().runJavaScript("location.href = '/survey'", 0)
    script = "document.querySelector('[name=campus]')?.value || ''"

    def filled():
        got = []
        session.view.page().runJavaScript(script, 0, got.append)
        settle(0.2)
        return got == ["見本キャンパス"]

    wait(filled, what=trick)


def test_broken_script_is_reported(start, site, wait, monkeypatch):
    from shuukatsu import autofill

    monkeypatch.setattr(autofill, "_script", lambda: "(function () { null.dummy; })")
    site.html["/entry"] = html("iweb")
    session = start("/entry")
    wait(lambda: "App gặp lỗi khi đọc trang này" in session.last_message)
    wait(lambda: scan.count_forms(session.account_id) == 1)


def test_watching_does_not_fill_again(start, site, wait, settle):
    """Ô người dùng xóa đi thì để yên, dù app vẫn đang nhìn trang."""
    site.html["/entry"] = html("iweb_survey")
    session = start("/entry", SURVEY)
    wait(lambda: "viền xanh" in session.last_message)
    page = session.view.page()
    page.runJavaScript("document.querySelector('[name=campus]').value = ''", 0)
    settle(3.5)
    got = []
    page.runJavaScript("document.querySelector('[name=campus]').value + '|'", 0, got.append)
    wait(lambda: got)
    assert got == ["|"]


def test_pages_sharing_one_address_are_all_filled(start, site, wait, settle):
    """Lỗi thật: i-web dùng một địa chỉ cho bốn trang, phanh tưởng là trang tự tải lại mãi."""
    site.html["/entry"] = html("iweb")
    session = start("/entry", {**GRADUATE, "campus": "見本キャンパス"})
    wait(lambda: "viền xanh" in session.last_message)
    steps = [
        ("/change-school", "iweb_school_list", "daicd", "見本大学"),
        ("/faculty", "iweb_faculty", "gkbcd", "工学研究科"),
        ("/change-school", "iweb_past_school", "gkbn", "大学"),
        ("/change-school", "iweb_school_list", "daicd", "見本中央大学"),
        ("/faculty", "iweb_past_faculty", "gkbcd", "工学部"),
        ("/change-school", "iweb_survey", "campus", "見本キャンパス"),
    ]
    for path, name, field, value in steps:
        site.html[path] = html(name)
        session.view.page().runJavaScript(f"location.href = '{path}'", 0)
        script = f"""[...document.querySelectorAll('[name={field}]')]
          .filter((e) => e.type !== 'radio' || e.checked).map((e) => e.value).join()"""

        def filled(script=script, value=value):
            got = []
            session.view.page().runJavaScript(script, 0, got.append)
            settle(0.15)
            return got == [value]

        wait(filled, what=name)


REBUILD = """<script>setTimeout(() => {
  const box = document.getElementById("upd_DynamicArea");
  box.innerHTML = box.innerHTML;
}, %d)</script>"""
SNAR = """JSON.stringify([...document.querySelectorAll("input, select")]
  .filter((el) => (el.type === "radio" ? el.checked : el.value)).map((el) => el.name))"""


def names(session, settle):
    got = []
    session.view.page().runJavaScript(SNAR, 0, got.append)
    settle(0.2)
    return json.loads(got[0]) if got else []


@pytest.mark.parametrize("delay", [300, 2500])
def test_form_rebuilt_by_the_page_is_filled_again(start, site, wait, settle, delay):
    """ASP.NET dựng lại cả form sau khi tải, phần vừa điền mất sạch."""
    site.html["/entry"] = html("snar") + REBUILD % delay
    session = start("/entry")
    settle(delay / 1000 + 0.5)
    wait(lambda: len(names(session, settle)) > 15, what="điền lại")
    filled = names(session, settle)
    assert "tbx_mail" in filled and "tbx_mail_R" in filled
    assert not [name for name in filled if name.startswith("wucLogin")]
    assert site.posts == []


def test_next_step_in_the_same_page_is_filled(start, site, wait, settle):
    """Bước sau của form hiện ra ngay trong trang, không có lần tải nào."""
    site.html["/entry"] = html("snar")
    session = start("/entry")
    wait(lambda: "tbx_mail" in names(session, settle))
    step = "<table><tr><th>大学名</th><td><input name=daigaku></td></tr></table>"
    script = f"document.getElementById('upd_DynamicArea').innerHTML = {json.dumps(step)}"
    session.view.page().runJavaScript(script, 0)
    wait(lambda: names(session, settle) == ["daigaku"], what="điền bước sau")


def test_rebuilt_form_that_keeps_answers_is_left_alone(start, site, wait, settle):
    """Site dựng lại form nhưng giữ nội dung: ô người dùng đã xóa vẫn để trống."""
    site.html["/entry"] = html("snar")
    session = start("/entry")
    wait(lambda: "tbx_mail" in names(session, settle))
    session.view.page().runJavaScript(
        """{ const box = document.getElementById("upd_DynamicArea");
        const cleared = document.querySelector("[name=tbx_addr2]");
        cleared.value = "";
        cleared.dispatchEvent(new Event("input", { bubbles: true }));
        for (const el of box.querySelectorAll("input")) el.setAttribute("value", el.value);
        for (const el of box.querySelectorAll("option"))
          el.toggleAttribute("selected", el.selected);
        box.innerHTML = box.innerHTML; }""",
        0,
    )
    settle(3.5)
    left = names(session, settle)
    assert "tbx_name1" in left and "tbx_addr2" not in left


WIDE = str.maketrans("()", "（）")
SNAR_PERSON = {
    **PERSON, "school_kana": "ミホンダイガク", "founder": "国立", "bunri": "理系",
    "field": "機械系", "job": "技術職",
}  # fmt: skip
CHOSEN = """JSON.stringify(Object.fromEntries([...document.querySelectorAll("select, input")]
  .filter((el) => (el.type === "radio" ? el.checked : el.value))
  .map((el) => [el.name, el.options ? el.selectedOptions[0].text : el.value])))"""


def snar_answers(session, settle):
    got = []
    session.view.page().runJavaScript(CHOSEN, 0, got.append)
    settle(0.2)
    return json.loads(got[0]) if got else {}


@pytest.mark.parametrize("in_place", [False, True])
def test_snar_steps_on_one_address(start, site, wait, settle, in_place):
    """Lỗi thật: mọi bước chung một địa chỉ nên bị phanh, và nhãn khác hẳn i-web."""
    site.html["/entry"] = html("snar")
    session = start("/entry", SNAR_PERSON)
    wait(lambda: "viền xanh" in session.last_message)
    steps = [
        ("survey", {"rbt_1": "0"}),
        ("school", {"lbx_GKType": "国立大学院", "lbx_Initial": "み"}),
        ("faculty", {"lbx_GKB": "工学研究科"}),
        ("department", {"lbx_GKK": "情報専攻", "ddl_Bnr": "理系", "ddl_GKKType": "工学/機械工学"}),
        ("password", {}),
    ]
    for name, want in steps:
        page = html(f"snar_{name}")
        site.html["/entry"] = page
        swap = f"""document.getElementById("form1").innerHTML = new DOMParser()
          .parseFromString({json.dumps(page)}, "text/html").getElementById("form1").innerHTML"""
        script = swap if in_place else "location.reload()"
        session.view.page().runJavaScript(script, 0)
        wait(lambda want=want: snar_answers(session, settle) == want, what=name)
    wait(lambda: "tự nhập" in session.last_message)
    assert site.posts == []


def test_question_added_after_a_choice(start, site, wait, settle):
    """Chọn xong loại trường thì trang mới hiện danh sách trường, các ô cũ vẫn còn."""
    schools = ("見本女子大学大学院", "見本大学大学院", "見本工業大学大学院")
    more = f"<select name=lbx_GK size=5><option>{'<option>'.join(schools)}</select>"
    script = f"""<script>document.querySelector("[name=lbx_Initial]")
      .addEventListener("change", () => setTimeout(() =>
        document.getElementById("form1").insertAdjacentHTML("beforeend", "{more}"), 900)
      )</script>"""
    site.html["/entry"] = html("snar_school") + script
    session = start("/entry", SNAR_PERSON)
    wait(lambda: snar_answers(session, settle).get("lbx_GK") == "見本大学大学院")


def test_missing_founder_is_named(start, site, wait):
    site.html["/entry"] = html("snar_school")
    session = start("/entry", {**SNAR_PERSON, "founder": ""})
    wait(lambda: "còn thiếu 国立・公立・私立" in session.last_message)


def test_chosen_school_is_hidden_in_samples():
    page = "<a id=x>見本大学大学院</a><select><option>見本大学大学院</select>"
    assert scan.hide_links(page, person.school_words(PERSON)).startswith("<a id=x>*</a><select>")
    assert "<option>見本大学" in scan.hide_links(page, ["見本大学"])


@pytest.mark.parametrize("field", ["情報系", ""])
def test_axol_questions_that_appear_one_by_one(start, site, wait, settle, field):
    """学位 chỉ hiện sau khi chọn 設置区分, 学部 và 学科 nạp dần sau khi chọn trường."""
    site.html["/entry"] = html("axol")
    session = start("/entry", {**SNAR_PERSON, "school_kana": "ガクダミー", "field": field})
    wait(lambda: "degree" in snar_answers(session, settle), what="学位")
    got = snar_answers(session, settle)
    assert (got["kubun"], got["kokushi"], got["degree"]) == ("0", "0", "0")
    assert got["initial"] == "ガ"  # trang dặn katakana, giữ dấu
    assert [got[f"keitai_{x}"] for x in "hml"] == ["090", "0000", "1111"]
    assert not [name for name in got if name.startswith("telg")]
    assert got["email"] == got["email2"] == "dummy@example.jp"
    assert (got["kanji_sei"], got["kana_na"]) == ("見本", "ハナコ")
    wait(lambda: "Đã điền 13 ô" in session.last_message)  # tính cả các ô của lượt trước

    session.view.page().runJavaScript("$('#jsAxolSchool_dcd_search').click()", 0)  # người dùng bấm
    wait(lambda: snar_answers(session, settle).get("paxcd") == "情報専攻", 10, what="学科")
    got = snar_answers(session, settle)
    assert (got["dcd"], got["bcd"]) == ("見本大学", "工学研究科(博士前期課程)".translate(WIDE))
    assert got["gakkei_self"] == "院／情報工学系"  # Hồ sơ để trống thì theo mã của 学科
    wait(lambda: "Đã điền 17 ô" in session.last_message)
    assert "学科系統" not in session.last_message  # đã điền rồi thì không nhắc thiếu nữa
    assert site.posts == []


def test_axol_first_department_is_not_mistaken_for_an_answer(start, site, wait, settle):
    site.html["/entry"] = html("axol")
    session = start("/entry", {**SNAR_PERSON, "department": "見本専攻", "field": ""})
    wait(lambda: "degree" in snar_answers(session, settle))
    session.view.page().runJavaScript("$('#jsAxolSchool_dcd_search').click()", 0)
    wait(lambda: "Site tự chọn sẵn 機械専攻" in session.last_message, 10)
    # 学科 chưa ai chọn thì không suy ra 学科系統 từ nó
    assert "gakkei_self" not in {k for k, v in snar_answers(session, settle).items() if "院" in v}


MAST_PERSON = {**SNAR_PERSON, "lab": "見本研究室", "professor": "見本 教授", "phone": ""}


def test_axol_first_login_form(start, site, wait, settle):
    """Lỗi thật: 上3桁, 専攻に一番近いもの, 担当教授名, 現在の連絡先と同じ đều bị bỏ trống."""
    site.html["/entry"] = html("axol_mast")
    session = start("/entry", MAST_PERSON)
    wait(lambda: "Đã điền" in session.last_message)
    got = snar_answers(session, settle)
    assert (got["yubing_h"], got["yubing_l"]) == ("100", "0001")
    assert (got["birth_Y"], got["birth_m"], got["birth_d"]) == ("2003", "04", "15")
    assert (got["keng"], got["jushog1"], got["jushog2"]) == ("東京都", "千代田区", "見本町1-2-3")
    assert (got["school_to_Y"], got["school_to_m"]) == ("2028", "03")
    assert (got["zemi"], got["memo5"]) == ("見本研究室", "見本 教授")
    assert (got["memo1"], got["memo17"]) == ("機械系", "技術系総合職")
    assert "memo18" not in got  # 障がい者手帳: người dùng tự trả lời
    assert "yubing_kaigai" not in got
    # Tick "giống liên lạc hiện tại" thì phần dưới để trống
    ticked = []
    session.view.page().runJavaScript(
        "[...document.querySelectorAll('input:checked')].map((e) => e.name).join()",
        0,
        ticked.append,
    )
    wait(lambda: ticked)
    assert ticked[0] == "jushosame"
    assert not [name for name in got if name in ("yubink_h", "jushok1", "telk_h")]
    assert site.posts == []


@pytest.mark.parametrize(
    "mine",
    [
        {"home_same": "", "home_zip": "0600000", "home_pref": "北海道", "home_city": "見本市"},
        # Cùng địa chỉ nhưng khác số điện thoại thì 連絡先 không giống nhau
        {
            "home_same": "", "home_zip": "1000001", "home_pref": "東京都",
            "home_city": "千代田区", "home_street": "見本町1-2-3",
            "home_building": "ダミー荘101", "home_phone": "03-0000-0000",
        },
    ],
)  # fmt: skip
def test_axol_other_home_contact_is_filled_not_ticked(start, site, wait, settle, mine):
    site.html["/entry"] = html("axol_mast")
    session = start("/entry", {**MAST_PERSON, **mine})
    wait(lambda: "Đã điền" in session.last_message)
    got = snar_answers(session, settle)
    assert got["kenk"] == mine["home_pref"]
    assert got["yubink_h"] == mine["home_zip"][:3]


def test_axol_professor_and_job_are_left_when_not_in_profile(start, site, wait, settle):
    site.html["/entry"] = html("axol_mast")
    session = start("/entry", {**MAST_PERSON, "professor": "", "job": ""})
    wait(lambda: "Hồ sơ còn thiếu 指導教員" in session.last_message)
    got = snar_answers(session, settle)
    assert "memo5" not in got and "技術" not in got.get("memo17", "")
