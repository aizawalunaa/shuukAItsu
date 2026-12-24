"""Tự điền hồ sơ vào form đăng ký, trong trình duyệt nhúng thật với site giả."""

import json
from pathlib import Path

import pytest
from conftest import SITE
from test_person import PERSON

from shuukatsu import person
from shuukatsu.paths import data_dir

FORMS = Path(__file__).parent / "fixtures" / "register"
VALUES = """JSON.stringify(Object.fromEntries([...document.querySelectorAll(
  "input:not([type=submit]):not([type=button]), select, textarea")]
  .filter((el) => el.type !== "radio" || el.checked)
  .map((el) => [el.name, el.type === "checkbox" ? el.checked : el.value])))"""


@pytest.fixture
def form(open_site, site, store, wait, settle):
    """Mở một form, trả về (session, giá trị các ô)."""

    def form(name, who=PERSON, by_user=False, host=SITE):
        if who:
            person.save(store, who)
        html = (FORMS / f"{name}.html").read_text(encoding="utf-8")
        site.html["/entry"] = html.replace('name="school"', 'name="school" value="dummy大学"')
        session = open_site(f"{host}/entry", login_id="", secret="")
        if by_user:
            settle(0.4)
            session.fill_person()
        if who:
            wait(lambda: "viền xanh" in session.last_message, what="điền xong")
        settle(0.4)
        return session, values(session, wait)

    return form


def values(session, wait):
    got = []
    session.view.page().runJavaScript(VALUES, 0, got.append)
    wait(lambda: got)
    return json.loads(got[0])


def test_table_form(form, site):
    session, got = form("table")
    expected = {
        "k1": "見本", "k2": "花子", "k3": "ミホン", "k4": "ハナコ",
        "y": "2003", "m": "4", "d": "15", "sex": "2",
        "z1": "100", "z2": "0001", "pref": "東京都",
        "addr1": "千代田区見本町１－２－３", "addr2": "ダミー荘101",
        "hz1": "100", "hz2": "0001", "haddr": "東京都千代田区見本町1-2-3　ダミー荘101",
        "t1": "090", "t2": "0000", "t3": "1111", "mob": "09000001111",
        "mail": "dummy@example.jp", "mail2": "dummy@example.jp",
        # Không phải việc của app
        "emergency": "", "wish": "", "new1": "", "new2": "", "agree": False,
    }  # fmt: skip
    assert got == expected
    assert site.posts == []  # không nút nào bị bấm
    assert "4 ô viền cam" in session.last_message


def test_div_form(form, site):
    _, got = form("divs")
    assert got == {
        "nick": "", "word": "", "n1": "見本", "n2": "花子", "n3": "みほん", "n4": "はなこ",
        "roman": "Mihon Hanako", "birth": "2003-04-15", "mail": "dummy@example.jp",
        "tel": "09000001111", "zip": "100-0001",
        "ad1": "東京都千代田区見本町1-2-3", "ad2": "ダミー荘101",
        "stype": "大学院(修士)", "school": "dummy大学",  # đã có sẵn thì giữ nguyên
        "faculty": "工学研究科", "dept": "情報専攻", "grad": "2028年3月", "pr": "",
    }  # fmt: skip
    assert site.posts == []


def test_flat_form(form, site):
    _, got = form("flat")
    assert got == {
        "full": "見本　花子", "kana": "ﾐﾎﾝ ﾊﾅｺ", "y": "平成15年", "m": "04", "d": "15",
        "local": "dummy", "domain": "example.jp", "home": "", "mob": "090-0000-1111",
        "pref": "東京", "rest": "千代田区見本町1-2-3　ダミー荘101", "parent": "", "hs": "",
    }  # fmt: skip
    assert site.posts == []


IWEB = {
    "kname1": "見本", "kname2": "花子", "yname1": "ミホン", "yname2": "ハナコ",
    "ybirth": "2003", "mbirth": "04", "dbirth": "15", "sexcd": "2",
    "gyubin1": "100", "gyubin2": "0001", "gken": "東京都",
    "gadrs1": "千代田区見本町１－２－３", "gadrs2": "ダミー荘１０１",
    "gtel1": "090", "gtel2": "0000", "gtel3": "1111",
    "adch": True,  # hồ sơ ghi giống 現住所: tick, và để trống phần dưới như form yêu cầu
    "kyubin1": "", "kyubin2": "", "kken": "", "kadrs1": "", "kadrs2": "",
    "ktel1": "", "ktel2": "", "ktel3": "",
    "bikoa": "ＡＩ研究室", "bikob": "",
    "syear": "2028", "smonth": "03", "shikbn": "卒業（修了）見込み",
    "account1": "dummy", "domain1": "example.jp", "account2": "dummy", "domain2": "example.jp",
    "account3": "", "domain3": "", "account4": "", "domain4": "",
}  # fmt: skip
HOME = {
    "home_zip": "060-0001", "home_pref": "北海道", "home_city": "札幌市",
    "home_street": "見本1", "home_phone": "011-000-1111",
}  # fmt: skip


def ask(session, wait, script):
    got = []
    session.view.page().runJavaScript(f"JSON.stringify({script})", 0, got.append)
    wait(lambda: got)
    return json.loads(got[0])


def test_iweb_form_with_drawn_controls(form, site, wait):
    session, got = form("iweb", who={**PERSON, "lab": "AI研究室"})
    assert got == IWEB
    assert site.posts == [] and ask(session, wait, "window.pressed || 0") == 0
    # Ô giả phải hiện đúng thứ đã chọn, không thì người dùng tưởng còn trống
    drawn = "[...document.querySelectorAll('.jqTransformSelectWrapper > div > span')]"
    shown = ask(session, wait, f"{drawn}.map((e) => e.textContent)")
    assert shown[:4] == ["2003", "04", "15", "東京都"]
    marked = "[...document.querySelectorAll('.jqTransformChecked')].length"
    assert ask(session, wait, marked) == 2  # 女 và 現住所と同じ
    assert "5 ô viền cam" in session.last_message  # サークル và 携帯アドレス, không tính 帰省先


SCHOOL = {**PERSON, "school_kana": "ダミーダイガク", "school_pref": "東京"}


def test_iweb_school_page(form, site, wait):
    """Trang này chỉ có nút tròn, và không câu nào là họ tên hay địa chỉ."""
    session, got = form("iweb_school", who=SCHOOL)
    assert got == {
        "gkbn": "大学院（修士）", "gon": "た", "dken": "東京都", "dken_search": True,
    }  # fmt: skip
    assert ask(session, wait, "window.level") == 1  # script của trang ở onclick có chạy
    drawn = "[...document.querySelectorAll('a.jqTransformRadio.jqTransformChecked')].length"
    assert ask(session, wait, drawn) == 3
    assert site.posts == []


def test_iweb_school_page_tells_what_the_person_lacks(open_site, site, store, wait, settle):
    person.save(store, PERSON)
    site.html["/entry"] = (FORMS / "iweb_school.html").read_text(encoding="utf-8")
    session = open_site(f"{SITE}/entry", secret="")
    wait(lambda: "学校名 (カナ), 学校の所在地" in session.last_message)
    settle(0.3)
    assert values(session, wait) == {"gkbn": "大学院（修士）", "dken_search": True}


@pytest.mark.parametrize(
    ("mine", "options", "chosen"),
    [
        ("博士前期課程", ["大学", "大学院（修士）", "大学院（博士）"], "大学院（修士）"),
        ("大学院 博士後期課程", ["大学", "大学院（修士）", "大学院（博士）"], "大学院（博士）"),
        ("学部", ["大学", "大学院（修士）", "短期大学"], "大学"),
        ("大学院", ["大学", "大学院（修士）", "大学院（博士）"], None),  # không rõ bậc nào
    ],
)
def test_school_type_spellings(open_site, site, store, wait, settle, mine, options, chosen):
    person.save(store, {**PERSON, "school_type": mine})
    radios = "".join(f"<label><input type=radio name=t value={o}>{o}</label>" for o in options)
    site.html["/entry"] = (
        "<dl><dt>氏名</dt><dd><input name=a></dd><dt>携帯番号</dt><dd><input name=b></dd>"
        f"<dt>メール</dt><dd><input name=c></dd><dt>学校区分</dt><dd>{radios}</dd></dl>"
    )
    session = open_site(f"{SITE}/entry", secret="")
    wait(lambda: "viền xanh" in session.last_message)
    settle(0.3)
    assert values(session, wait).get("t") == chosen


SURVEY = {
    **PERSON, "field": "情報系", "campus": "見本キャンパス", "theme": "ダミーの研究",
    "research": "ダミーの研究です。\n概要はこちら。", "hs_name": "見本高等学校",
    "hs_entrance": "2018-04", "hs_graduation": "2021-03", "entrance": "2026-04",
}  # fmt: skip
BY_HAND = {"why": "", "event": "", "why2": "", "handicap2": ""}  # tùy công ty, hoặc nhạy cảm


def test_snar_form(form, site):
    session, got = form("snar")
    assert (got["tbx_name1"], got["tbx_name2"]) == ("見本", "花子")
    assert (got["tbx_kana1"], got["tbx_kana2"]) == ("ミホン", "ハナコ")
    assert got["tbx_mail"] == got["tbx_mail_R"] == "dummy@example.jp"  # dòng "再入力" ngay dưới
    assert got["tbx_smail"] == got["tbx_smail_R"] == ""  # hồ sơ không có email phụ
    assert (got["ddl_birthY"], got["ddl_birthM"], got["ddl_birthD"]) == ("2003", "4", "15")
    assert (got["ddl_sotsuyY"], got["ddl_sotsuyM"]) == ("2028", "3")
    assert (got["tbx_zip1"], got["ddl_ken"]) == ("100", "東京都")
    # Ô đăng nhập ở đầu trang: không điền, không tính là ô còn trống
    assert got["wucLoginForm$tbx_id"] == got["wucLoginForm$tbx_password"] == ""
    assert "Còn 2 ô viền cam" in session.last_message
    assert site.posts == []


def test_iweb_survey(form, site, wait):
    session, got = form("iweb_survey", who=SURVEY)
    assert got == {
        **BY_HAND, "stype": "大学院（修士）", "field": "情報系", "campus": "見本キャンパス",
        "research": "ダミーの研究です。\n概要はこちら。", "hs": "見本高等学校",
        "h1": "2018", "h2": "04", "h3": "2021", "h4": "03",
    }  # fmt: skip
    assert site.posts == [] and ask(session, wait, "window.pressed || 0") == 0


def test_iweb_survey_names_what_is_missing(open_site, site, store, wait, settle):
    person.save(store, {**PERSON, "entrance": "2026-04", "research": "あ" * 201})
    site.html["/entry"] = (FORMS / "iweb_survey.html").read_text(encoding="utf-8")
    session = open_site(f"{SITE}/entry", secret="")
    wait(lambda: "có 201 chữ, form chỉ nhận 200" in session.last_message)
    settle(0.3)
    got = values(session, wait)
    # Thiếu thông tin 高校 thì để trống, không lấy của đại học
    assert [got[k] for k in ("research", "hs", "h1", "h2", "h3", "h4", "campus")] == [""] * 7
    person.save(store, {**PERSON, "research": "ngắn"})
    session.fill_person()
    wait(
        lambda: (
            "Hồ sơ còn thiếu 学科系統, キャンパス, 高校名, 高校 入学年月" in session.last_message
        )
    )


@pytest.mark.parametrize(
    ("mine", "expected"), [("情報系", "情報・通信系"), ("電気電子系", ""), ("機械工学系", "機械系")]
)
def test_field_groups_differ_between_sites(open_site, site, store, wait, settle, mine, expected):
    person.save(store, {**PERSON, "field": mine})
    options = "".join(f"<option>{o}</option>" for o in ("", "環境情報系", "情報・通信系", "機械系"))
    site.html["/entry"] = (
        "<dl><dt>氏名</dt><dd><input name=a></dd><dt>携帯番号</dt><dd><input name=b></dd>"
        f"<dt>メール</dt><dd><input name=c></dd><dt>専攻分野</dt><dd><select name=f>{options}"
        "</select></dd></dl>"
    )
    session = open_site(f"{SITE}/entry", secret="")
    wait(lambda: "Đã điền" in session.last_message)
    settle(0.3)
    assert values(session, wait)["f"] == expected


def test_high_school_section(open_site, site, store, wait, settle):
    person.save(store, SURVEY)
    site.html["/entry"] = (
        "<h2>高等学校</h2><dl><dt>学校名</dt><dd><input name=h></dd><dt>学科</dt>"
        "<dd><input name=hd></dd><dt>卒業年</dt><dd><input name=hy></dd></dl>"
        "<h2>大学</h2><dl><dt>大学名</dt><dd><input name=u></dd><dt>卒業年月</dt>"
        "<dd><input name=uy></dd><dt>志望テーマ</dt><dd><input name=w></dd>"
        "<dt>研究テーマ</dt><dd><input name=t></dd></dl>"
    )
    session = open_site(f"{SITE}/entry", secret="")
    wait(lambda: "Đã điền" in session.last_message)
    settle(0.3)
    assert values(session, wait) == {
        "h": "見本高等学校", "hd": "", "hy": "2021", "u": "見本大学", "uy": "2028/03",
        "w": "", "t": "ダミーの研究",
    }  # fmt: skip


def test_two_schools_on_one_page(open_site, site, store, wait, settle):
    person.save(store, {
        **PERSON, "entrance": "2026-04", "prev_school": "見本中央大学", "prev_faculty": "工学部",
        "prev_department": "情報工学科", "prev_graduation": "2015-03",
    })  # fmt: skip
    years = "<option></option>" + "".join(f"<option>{y}</option>" for y in range(2020, 2030))
    months = "<option></option>" + "".join(f"<option>{m}</option>" for m in range(1, 13))
    site.html["/entry"] = (
        "<dl><dt>氏名</dt><dd><input name=a></dd></dl>"
        "<h2>大学院</h2><dl><dt>大学院名</dt><dd><input name=s1></dd><dt>研究科</dt>"
        "<dd><input name=f1></dd><dt>専攻</dt><dd><input name=d1></dd></dl>"
        "<h2>出身大学</h2><dl><dt>大学名</dt><dd><input name=s2></dd><dt>学部</dt>"
        "<dd><input name=f2></dd><dt>学科</dt><dd><input name=d2></dd>"
        f"<dt>卒業年月</dt><dd><select name=y>{years}</select>年"
        f"<select name=m>{months}</select>月</dd></dl>"
    )
    session = open_site(f"{SITE}/entry", secret="")
    wait(lambda: "Đã điền" in session.last_message)
    settle(0.3)
    assert values(session, wait) == {
        "a": "見本　花子", "s1": "見本大学", "f1": "工学研究科", "d1": "情報専攻",
        "s2": "見本中央大学", "f2": "工学部", "d2": "情報工学科",
        "y": "", "m": "",  # không có năm 2015 thì không điền riêng tháng
    }  # fmt: skip


def test_iweb_other_home_address(form):
    _, got = form("iweb", who={**PERSON, **HOME, "home_same": ""})
    assert got["adch"] is False
    assert (got["kyubin1"], got["kken"], got["kadrs1"]) == ("060", "北海道", "札幌市見本１")
    assert [got[f"ktel{i}"] for i in "123"] == ["011", "000", "1111"]


def test_same_address_box_of_someone_else_is_left_alone(open_site, site, store, wait, settle):
    person.save(store, PERSON)
    box = "<p><input type=checkbox name={}><label>現住所と同じ</label></p>"
    site.html["/entry"] = (
        "<dl><dt>氏名</dt><dd><input name=a></dd><dt>携帯番号</dt><dd><input name=b></dd>"
        "<dt>メール</dt><dd><input name=c></dd></dl>"
        f"<h2>保護者の住所</h2>{box.format('parent')}<h2>その他</h2>{box.format('unknown')}"
        "<p><input type=checkbox name=agree><label>規約に同意する</label></p>"
    )
    session = open_site(f"{SITE}/entry", secret="")
    wait(lambda: "viền xanh" in session.last_message)
    settle(0.3)
    got = values(session, wait)
    assert got["a"] and not (got["parent"] or got["unknown"] or got["agree"])


def test_labels_with_notes_and_warnings_are_not_mistaken(open_site, site, store, wait, settle):
    """Lỗi thật: ô クラブ名 bị điền tên kana vì đoạn chú ý ở đầu trang có chữ カナ."""
    person.save(store, PERSON)
    site.html["/entry"] = (
        "<p>半角カナは使用不可</p><dl>"
        "<p>メールは使えません</p>"
        "<dt>クラブ名（全角入力50文字まで）</dt><dd><input name=club></dd>"
        "<dt>趣味（カナ可）</dt><dd><input name=hobby></dd>"
        "<dt>氏名（カナ）</dt><dd><input name=kana></dd>"
        "<dt>携帯番号（半角入力）</dt><dd><input name=mobile></dd>"
        "<dt>E-mail（半角入力）</dt><dd><input name=mail></dd></dl>"
    )
    session = open_site(f"{SITE}/entry", secret="")
    wait(lambda: "viền xanh" in session.last_message)
    settle(0.3)
    assert values(session, wait) == {
        "club": "", "hobby": "", "kana": "ミホン　ハナコ",
        "mobile": "090-0000-1111", "mail": "dummy@example.jp",
    }  # fmt: skip


def test_nothing_happens_without_a_person(form):
    session, got = form("flat", who=None)
    assert got["full"] == got["mob"] == ""
    session.fill_person()
    assert "Chưa có hồ sơ" in session.last_message


def test_unknown_site_waits_for_the_user(form, open_site, site, store, wait, settle):
    from PySide6.QtCore import QUrl

    session, _ = form("flat")
    session.view.load(QUrl("https://other.example.com/entry"))
    wait(lambda: len(session.loads) == 2)
    settle()
    assert values(session, wait)["full"] == ""
    session.fill_person()
    wait(lambda: "viền xanh" in session.last_message)
    assert values(session, wait)["full"] == "見本　花子"


def test_known_system_is_filled(form):
    _, got = form("flat", host="https://mypage.1234.i-webs.jp")
    assert got["full"] == "見本　花子"


def test_search_box_is_not_a_form(open_site, site, store, wait, settle):
    person.save(store, PERSON)
    site.html["/entry"] = "<p>メールアドレス <input name=a></p><p>氏名 <input name=b></p>"
    session = open_site(f"{SITE}/entry", secret="")
    settle()
    assert values(session, wait) == {"a": "", "b": ""}
    session.fill_person()
    wait(lambda: values(session, wait) == {"a": "dummy@example.jp", "b": "見本　花子"})


def test_page_that_reloads_on_change_does_not_loop(open_site, site, store, wait, settle):
    person.save(store, PERSON)
    site.html["/entry"] = (
        "<dl onchange='location.reload()'><dt>氏名</dt><dd><input></dd>"
        "<dt>携帯番号</dt><dd><input></dd><dt>メール</dt><dd><input></dd></dl>"
    )
    open_site(f"{SITE}/entry", secret="")
    settle(2.5)
    count = site.gets.count("/entry")
    settle(1)
    # Lần mở đầu và 3 lần điền, mỗi lần đổi 3 ô nên trang tự tải lại tối đa 3 lần
    assert site.gets.count("/entry") == count <= 1 + 3 * 3


def test_form_sample_has_no_personal_data(form, wait):
    session, _ = form("table")
    session.save_form()
    wait(lambda: "mẫu form số 1" in session.last_message)
    text = (data_dir() / "scan" / f"{session.account_id}-form-1.html").read_text(encoding="utf-8")
    for expected in ("郵便番号", "東京都", 'maxlength="3"', "確認画面へ", 'name="k1"'):
        assert expected in text
    for secret in ("見本", "ミホン", "dummy@example.jp", "09000001111", "ダミー荘"):
        assert secret not in text


@pytest.mark.parametrize("name", ["iweb", "iweb_school"])
def test_iweb_sample_does_not_show_what_was_chosen(form, wait, name):
    """Ô giả của i-web viết lựa chọn thành chữ trên trang, không phải value của ô."""
    session, _ = form(name, who=SCHOOL)
    session.save_form()
    wait(lambda: "mẫu form số 1" in session.last_message)
    text = (data_dir() / "scan" / f"{session.account_id}-form-1.html").read_text(encoding="utf-8")
    assert "jqTransform" in text and "東京都" in text  # vẫn còn khung và các lựa chọn
    assert "jqTransformChecked" not in text
    for chosen in ("2003", "15", "東京都"):
        assert f"<span>{chosen}" not in text


def test_popup_form_is_filled(form, site, wait):
    session, _ = form("flat")
    site.html["/popup"] = site.html["/entry"]
    popup = session.open_popup()
    from PySide6.QtCore import QUrl

    popup.load(QUrl(f"{SITE}/popup"))
    got = []

    def filled():
        popup.page().runJavaScript("(document.forms[0]?.full.value) || ''", 0, got.append)
        return "見本　花子" in got

    wait(filled)


def test_person_page_saves_by_itself(window, store, wait):
    window.show_page("person")
    page = window.person
    page.fields["family"].setText("見本")
    page.fields["family"].textEdited.emit("見本")
    wait(lambda: person.load(store) == {"family": "見本"})
    page.fields["birth"].setText("15/4")
    page.fields["birth"].textEdited.emit("15/4")
    window.show_dashboard()  # rời trang thì lưu ngay
    assert person.load(store)["birth"] == "15/4"
    window.show_page("person")
    assert not page._warnings["birth"].isHidden()
    page.fields["research"].setPlainText("ダミー\n二行目")  # ô nhiều dòng cũng tự lưu
    page.flush()
    assert person.load(store)["research"] == "ダミー\n二行目"
    for key, field in page.fields.items():  # không mục nào bị bỏ sót khi lưu
        field.setText(f"dummy {key}")
        field.textEdited.emit(field.text())
    page.flush()
    saved = person.load(store)
    assert {key: saved.get(key) for key in person.KEYS} == {k: f"dummy {k}" for k in person.KEYS}
    page.home_same.setChecked(True)
    assert not page.fields["home_zip"].isEnabled()
    page.flush()
    assert person.load(store)["home_same"] == "1"


@pytest.mark.parametrize(
    ("label", "options", "expected"),
    [
        ("Q3", ["", "文系", "理系"], "理系"),
        ("区分A", ["", "理工学部", "工学研究科", "文学部", "法学部"], "工学研究科"),
        ("種別B", ["", "国立", "公立", "私立", "日本国外"], "公立"),
        ("課程", ["", "修士", "博士"], "修士"),
        ("ご所属", ["", "見本女子大学", "見本大学", "見本工業大学"], "見本大学"),
        ("保護者の情報", ["", "文系", "理系"], ""),  # của người khác
        ("ご希望", ["", "東京", "大阪", "名古屋"], ""),  # không đoán bừa
        ("学部", ["", "理工学研究科", "大学院工学研究科"], ""),  # gần giống thì không chọn
    ],
)
def test_choices_tell_the_question(open_site, site, store, wait, settle, label, options, expected):
    """Nhãn viết kiểu lạ thì nhận ra câu hỏi qua các lựa chọn."""
    person.save(store, {**PERSON, "bunri": "理系", "founder": "公立"})
    choices = "".join(f"<option value='{o}'>{o}</option>" for o in options)
    site.html["/entry"] = (
        "<form><table><tr><th>氏名</th><td><input name=n></td></tr><tr><th>メール</th><td>"
        f"<input name=m></td></tr><tr><th>{label}</th><td><select name=q>{choices}</select></td>"
        "</tr></table></form>"
    )
    session = open_site(f"{SITE}/entry", login_id="", secret="")
    settle(0.4)
    session.fill_person()
    wait(lambda: "viền xanh" in session.last_message)
    assert values(session, wait)["q"] == expected
