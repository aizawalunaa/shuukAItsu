"""Bộ lọc trước khi gửi AI: tên, ID bị trang viết tách ra vẫn phải che."""

import re
from datetime import date

import pytest

from shuukatsu import person
from shuukatsu.redact import HIDDEN, redact

WHO = {"family": "DUMMYO", "given": "VANDUMMY", "mobile": "080-0000-1111"}


@pytest.mark.parametrize(
    "shown",
    [
        "DUMMYO VAN DUMMY",
        "DUMMYO　VAN　DUMMY",
        "ＤＵＭＭＹＯ ＶＡＮ ＤＵＭＭＹ",
        "Van\u00a0Dummy",
        "VANDUMMY",
    ],
)
def test_name_written_apart_is_hidden(shown):
    text = redact(f"{shown}さま、こんにちは", person.private_words(WHO))
    assert "dummy" not in text.lower() and "van" not in text.lower() and "ＶＡＮ" not in text
    assert HIDDEN in text and text.endswith("さま、こんにちは")


def test_id_and_phone_written_apart_are_hidden():
    words = ["dummy-7788", *person.private_words(WHO)]
    assert "7788" not in redact("ID: dummy-77 88", words)
    assert "1111" not in redact("TEL 080 0000 1111", words)


def test_short_words_do_not_swallow_the_page():
    text = "A 社 B 社 12 月 24 日 van dum"
    assert redact(text, ["AB", "1224", "vand"]) == text


# --- mọi cách viết của cùng một thông tin ---
PERSON = {
    "family": "見本",
    "given": "太",
    "family_kana": "ミホン",
    "given_kana": "ダン",
    "birth": "2003-04-05",
    "mobile": "090-0000-1234",
    "street": "見本町1-2-13",
    "professor": "模型 教太郎",
    "lab": "模型研究室",
}


def hide(text: str) -> str:
    return redact(text, person.private_words(PERSON, date(2026, 12, 25)))


@pytest.mark.parametrize(
    "shown",
    [
        "太さん",
        "太 様",
        "見本・太",
        "ﾐﾎﾝ",
        "みほん",
        "ﾀﾞﾝ さん",
        "ミホンダン",
        "平成15年4月5日",
        "平成１５年０４月０５日",
        "H15.4.5",
        "2003/04/05",
        "23歳",
        "年齢：23",
        "090(0000)1234",
        "090（0000）1234",
        "(090)0000-1234",
        "090‐0000‐1234",
        "090ー0000ー1234",
        "+81-90-0000-1234",
        "見本町1丁目2番13号",
        "見本町一丁目二番十三号",
        "見本町一ー二ー一三",
        "見本町1の2の13",
        "模型教太郎",
        "模型　教太郎",
        "模型先生",
        "模型研",
        "受験番号：A-12345",
        "受検番号\n0012345",
        "マイページID AB12CD",
    ],
)
def test_other_ways_to_write_the_same_thing(shown):
    clean = hide(f"前 {shown} 後")
    assert HIDDEN in clean
    left = clean.replace(HIDDEN, "")
    assert not re.search(r"\d{2}|太|模型|ほん|ﾎﾝ|ダン|ﾀﾞﾝ|二番", left), left


@pytest.mark.parametrize(
    "text",
    [
        "太陽光発電の設計 太い線",
        "説明会 2026年12月23日 13:00~14:00",
        "平成15年設立 23名 1丁目 2番目",
        "情報システム研究 模型を作る",
        "受験番号は5桁です",
        "受験番号の通知 2027/01/15",
        "受付番号 2027年1月15日 締切",
        "エントリー番号をご確認ください",
        "ダンス サークル",
    ],
)
def test_ordinary_words_are_left_alone(text):
    assert hide(text) == text


def test_era_changes_in_the_middle_of_a_year():
    words = lambda day: person.private_words({"birth": day})  # noqa: E731
    assert "平成31年4月30日" in words("2019-04-30") and "令和元年5月1日" in words("2019-05-01")
    assert "昭和64年1月7日" in words("1989-01-07") and "平成1年1月8日" in words("1989-01-08")


def test_age_before_and_after_the_birthday():
    ages = [person.private_words(PERSON, date(2026, 4, d)) for d in (4, 5)]
    assert "22歳" in ages[0] and "23歳" in ages[1]
