"""Hồ sơ: đọc, kiểm tra định dạng, che thông tin cá nhân trước khi gửi AI."""

import pytest

from shuukatsu import autofill, person, scan
from shuukatsu.adapters import known_host
from shuukatsu.redact import redact

PERSON = {
    "family": "見本",
    "given": "花子",
    "family_kana": "みほん",
    "given_kana": "ﾊﾅｺ",
    "family_roman": "Mihon",
    "given_roman": "Hanako",
    "birth": "2003-04-15",
    "gender": "女性",
    "email": "dummy@example.jp",
    "mobile": "09000001111",
    "zip": "1000001",
    "pref": "東京都",
    "city": "千代田区",
    "street": "見本町1-2-3",
    "building": "ダミー荘101",
    "home_same": "1",
    "school_type": "大学院（修士）",
    "school": "見本大学",
    "faculty": "工学研究科",
    "department": "情報専攻",
    "graduation": "2028-03",
}


def test_save_and_load(store):
    assert person.load(store) == {}
    person.save(store, {**PERSON, "city": " 千代田区 ", "lab": "  "})
    assert person.load(store) == PERSON
    store.set_setting(person.SETTING, "hỏng")
    assert person.load(store) == {}


@pytest.mark.parametrize(
    ("text", "parts"),
    [
        ("2003-04-15", [2003, 4, 15]),
        ("２００３年４月１５日", [2003, 4, 15]),
        ("20030415", [2003, 4, 15]),
        ("2028/3", [2028, 3]),
        ("2003-13-01", []),
        ("15/04/2003", []),
        ("", []),
    ],
)
def test_dates(text, parts):
    assert person.date_parts(text) == parts


def test_phone_and_kana():
    assert person.phone_parts("09000001111") == ["090", "0000", "1111"]
    assert person.phone_parts("03-0000-1111") == ["03", "0000", "1111"]
    assert person.phone_parts("0300001111") == []  # không biết tách ở đâu
    assert person.katakana("みほん ﾀﾞﾐｰ") == "ミホン ダミー"


def test_problems_are_not_sent_to_the_page():
    bad = {"birth": "15/4", "zip": "12", "email": "dummy", "phone": "0300001111"}
    assert set(person.problems(bad)) == set(bad)
    page = person.for_page(bad)
    assert page["dates"]["birth"] == page["now"]["zip"] == page["now"]["phone"] == []
    assert page["email"] == ""
    assert person.problems(PERSON) == {}


def test_private_words_are_hidden_from_ai():
    words = person.private_words(PERSON)
    text = (
        "見本 花子 様 ミホン ハナコ 2003年4月15日 dummy@example.jp 090-0000-1111 "
        "〒100-0001 東京都千代田区見本町1-2-3 ダミー荘１０１ 工学研究科 アンケート 2028年3月卒"
    )
    clean = redact(text, words)
    for secret in ("花子", "ハナコ", "2003年", "dummy@", "0000", "見本町", "ダミー荘"):
        assert secret not in clean
    for useful in ("東京都", "工学研究科", "アンケート", "2028年3月卒"):
        assert useful in clean


def test_when_to_fill_by_itself():
    home = "https://mypage.example.jp/login"
    assert autofill.trusted("https://mypage.example.jp/entry", home)
    assert autofill.trusted("https://mypage.1234.i-webs.jp/x/entry", home)
    assert not autofill.trusted("https://other.example.jp/entry", home)
    assert not autofill.trusted("http://mypage.example.jp/entry", home)
    assert not known_host("https://axol.jp.example.com/")


def test_brake_stops_endless_reload():
    brake = autofill.Brake()
    assert [brake.allow("https://a/x?1", t) for t in (0, 1, 2, 3)] == [True, True, True, False]
    assert brake.allow("https://a/y", 3)
    assert brake.allow("https://a/x?2", 60)
    # Nhiều trang của một form dùng chung địa chỉ, xen giữa là trang khác
    brake = autofill.Brake()
    assert all(brake.allow(f"https://a/{p}", t) for t, p in enumerate("xyxxyxxyx"))
    # Hai trang đẩy qua đẩy lại thì vẫn phải dừng
    brake = autofill.Brake()
    assert not all(brake.allow(f"https://a/{p}", 0) for p in "xy" * 12)


def test_form_samples_are_numbered(data):
    url = "https://a.example.jp/entry?token=dummy"
    assert scan.save_form(1, url, "<form>1 dummy-id</form>", ["dummy-id"]) == 1
    assert scan.save_form(1, url, "<form>2</form>", []) == 2
    assert scan.save_form(1, url, "<form>2</form>", []) == 2
    first = (data / "scan" / "1-form-1.html").read_text(encoding="utf-8")
    assert "token" not in first and "dummy-id" not in first
    scan.forget(1)
    assert not list((data / "scan").glob("*"))


def test_home_address_same_as_now():
    now = {k: PERSON[k] for k in ("zip", "pref", "city", "street", "building")}
    typed_again = {**now, **{f"home_{k}": v for k, v in now.items()}}
    assert person.for_page(PERSON)["same"]
    assert person.for_page(typed_again)["same"]
    assert not person.for_page({**typed_again, "home_street": "khác"})["same"]
    assert not person.for_page(now)["same"]  # chưa nhập thì không đoán


@pytest.mark.parametrize(
    ("text", "first"),
    [
        ("ダミー大学", "た"),
        ("ぱ", "は"),
        ("ﾐﾎﾝ", "み"),
        ("ヴ", "う"),
        ("ョ", "よ"),
        ("見本", ""),
        ("", ""),
    ],
)
def test_initial(text, first):
    assert person.initial(text) == first


def test_former_school():
    who = {**PERSON, "school": "見本大学大学院", "school_kana": "ミホン", "school_pref": "東京都"}
    stayed = person.for_page({**who, "prev_school": "見本大学"})
    assert stayed["graduate"]
    assert (stayed["past"]["text"]["school_initial"], stayed["past"]["text"]["school_pref"]) == (
        "み",
        "東京都",
    )
    moved = person.for_page({**who, "prev_school": "別大学"})["past"]["text"]
    assert (moved["school_initial"], moved["school_pref"]) == ("", "")
    assert not person.for_page({**who, "school_type": "大学", "faculty": "工学部"})["graduate"]
    assert "prev_entrance" in person.problems({"prev_entrance": "năm ngoái"})


@pytest.mark.parametrize(
    ("kana", "plain", "voiced"),
    [("ミホン", "み", "み"), ("ガクダミー", "か", "が"), ("ぱく", "は", "ぱ"), ("ABC", "", "")],
)
def test_school_initial(kana, plain, voiced):
    assert (person.initial(kana), person.initial_voiced(kana)) == (plain, voiced)


def test_degree_comes_from_the_school_type():
    types = ("大学院（修士）", "博士前期課程", "大学院（博士）", "大学")
    assert [person.degree(text) for text in types] == ["修士", "修士", "博士", ""]
