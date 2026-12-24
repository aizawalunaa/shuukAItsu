"""Hồ sơ của người dùng, để điền form đăng ký. Không có mật khẩu.

Lưu thông tin của người dùng, không lưu form: mỗi site hỏi cùng những thứ này theo một kiểu khác.
Đổi sang đúng kiểu của từng ô là việc của register_page.js.
"""

import json
import re
import unicodedata
from datetime import date

from .store import Store

SETTING = "person"

# (tên phần, ((khóa, nhãn, ví dụ), ...))
SECTIONS = (
    (
        "Họ tên",
        (
            ("family", "姓", "như bạn muốn hiện ở ô 氏名"),
            ("given", "名", ""),
            ("family_kana", "セイ", "katakana, app tự đổi sang hiragana hoặc nửa giác khi cần"),
            ("given_kana", "メイ", ""),
            ("family_roman", "姓 (ローマ字)", ""),
            ("given_roman", "名 (ローマ字)", ""),
            ("birth", "生年月日", "2003-04-15"),
            ("gender", "性別", "男性, 女性, hoặc để trống để tự chọn"),
            ("nationality", "国籍", ""),
        ),
    ),
    (
        "Liên lạc",
        (
            ("email", "メールアドレス", ""),
            ("email2", "メールアドレス 2", "để trống nếu chỉ dùng một địa chỉ"),
            ("mobile", "携帯電話", "090-0000-0000"),
            ("phone", "固定電話", "có dấu gạch, để trống nếu không có"),
        ),
    ),
    (
        "現住所",
        (
            ("zip", "郵便番号", "000-0000"),
            ("pref", "都道府県", "東京都"),
            ("city", "市区町村", ""),
            ("street", "町名・番地", ""),
            ("building", "建物名・部屋番号", ""),
        ),
    ),
    (
        "帰省先",
        (
            ("home_zip", "郵便番号", "000-0000"),
            ("home_pref", "都道府県", ""),
            ("home_city", "市区町村", ""),
            ("home_street", "町名・番地", ""),
            ("home_building", "建物名・部屋番号", ""),
            ("home_phone", "電話番号", ""),
        ),
    ),
    (
        "Trường",
        (
            ("school_type", "学校区分", "大学, 大学院(修士)..."),
            ("founder", "国立・公立・私立", "ghi 国立, 公立 hoặc 私立"),
            ("school", "学校名", ""),
            ("school_kana", "学校名 (カナ)", "có form hỏi chữ đầu của tên trường"),
            ("school_pref", "学校の所在地", "tỉnh nơi trường đặt, vd 東京都"),
            ("faculty", "学部・研究科", ""),
            ("department", "学科・専攻", ""),
            ("field", "学科系統", "情報系, 機械系, 電気・電子系..."),
            ("campus", "キャンパス", "vd ○○キャンパス"),
            ("lab", "研究室・ゼミ", ""),
            ("professor", "指導教員", "tên giáo sư hướng dẫn, có form hỏi 担当教授名"),
            ("bunri", "文理", "文系 hoặc 理系"),
            ("entrance", "入学年月", "2024-04"),
            ("graduation", "卒業 (見込) 年月", "2028-03"),
        ),
    ),
    (
        "研究",
        (
            ("theme", "研究テーマ", "tên đề tài, một dòng"),
            ("research", "研究内容", "đề tài và tóm tắt. Nhiều form chỉ cho 200 chữ"),
        ),
    ),
    (
        "Nguyện vọng",
        (("job", "希望職種", "技術職, 事務職... Để trống nếu muốn tự chọn ở từng công ty"),),
    ),
    (
        "出身大学 (chỉ khi đang học 大学院)",
        (
            ("prev_school_type", "学校区分", "大学, 高等専門学校, 外国大学..."),
            ("prev_founder", "国立・公立・私立", "để trống nếu cùng trường với 大学院"),
            ("prev_school", "学校名", ""),
            ("prev_school_kana", "学校名 (カナ)", "để trống nếu cùng trường với 大学院"),
            ("prev_school_pref", "学校の所在地", "để trống nếu cùng trường với 大学院"),
            ("prev_faculty", "学部", "工学部"),
            ("prev_department", "学科・コース", "ghi như trên form, vd 見本工学科 サンプルコース"),
            ("prev_entrance", "入学年月", "2020-04"),
            ("prev_graduation", "卒業年月", "2024-03"),
        ),
    ),
    (
        "高校",
        (
            ("hs_name", "高校名", "tên chính thức"),
            ("hs_entrance", "入学年月", "2017-04"),
            ("hs_graduation", "卒業年月", "2020-03"),
        ),
    ),
)
KEYS = tuple(key for _, fields in SECTIONS for key, _, _ in fields)
LONG = ("research",)  # mục viết nhiều dòng
PAST = "prev_"  # tiền tố của 出身大学
HOME_SAME = "home_same"  # "1": 帰省先 giống 現住所


def load(store: Store) -> dict[str, str]:
    try:
        saved = json.loads(store.get_setting(SETTING) or "{}")
    except ValueError:
        return {}
    return {k: str(v) for k, v in saved.items() if k in (*KEYS, HOME_SAME) and v}


def save(store: Store, person: dict[str, str]) -> None:
    clean = {k: v.strip() for k, v in person.items() if v.strip()}
    store.set_setting(SETTING, json.dumps(clean, ensure_ascii=False))


def _digits(text: str) -> str:
    return re.sub(r"\D", "", unicodedata.normalize("NFKC", text))


def date_parts(text: str) -> list[int]:
    """[năm, tháng, ngày] hoặc [năm, tháng]. Rỗng nếu không đọc được."""
    text = unicodedata.normalize("NFKC", text).strip()
    match = re.fullmatch(r"(\d{4})\D+(\d{1,2})(?:\D+(\d{1,2}))?\D*", text)
    match = match or re.fullmatch(r"(\d{4})(\d{2})(\d{2})?", text)
    parts = [int(p) for p in match.groups() if p] if match else []
    good = parts and 1900 <= parts[0] <= 2100 and 1 <= parts[1] <= 12
    return parts if good and (len(parts) < 3 or 1 <= parts[2] <= 31) else []


def phone_parts(text: str) -> list[str]:
    """Ba phần của số điện thoại. Số cố định không có dấu gạch thì không biết tách ở đâu."""
    parts = [p for p in re.split(r"\D+", unicodedata.normalize("NFKC", text)) if p]
    if len(parts) == 3:
        return parts
    whole = "".join(parts)
    if re.fullmatch(r"0[5789]0\d{8}", whole):
        return [whole[:3], whole[3:7], whole[7:]]
    return []


def zip_parts(text: str) -> list[str]:
    whole = _digits(text)
    return [whole[:3], whole[3:]] if len(whole) == 7 else []


def katakana(text: str) -> str:
    """Katakana toàn giác, dù người dùng gõ hiragana hay nửa giác."""
    text = unicodedata.normalize("NFKC", text)
    return "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c for c in text)


def initial(text: str) -> str:
    """Chữ đầu trong bảng 五十音: hiragana, cỡ thường, không có dấu ゛゜."""
    first = unicodedata.normalize("NFD", katakana(text.strip()))[:1]
    if not "ァ" <= first <= "ヶ":
        return ""
    first = first.translate(str.maketrans("ァィゥェォッャュョヮヵヶ", "アイウエオツヤユヨワカケ"))
    return chr(ord(first) - 0x60)


def initial_voiced(text: str) -> str:
    """Như initial() nhưng giữ dấu ゛゜: "が", "ぱ"."""
    marks = unicodedata.normalize("NFD", katakana(text.strip())[:1])[1:]
    return unicodedata.normalize("NFC", initial(text) + marks) if initial(text) else ""


def degree(school_type: str) -> str:
    """学位 lấy từ 学校区分. 博士前期課程 là bậc 修士."""
    if re.search("修士|前期", school_type):
        return "修士"
    return "博士" if "博士" in school_type else ""


def problems(person: dict[str, str]) -> dict[str, str]:
    """Mục đã nhập nhưng app không đọc được, nên sẽ không điền."""
    checks = (
        (("birth",), lambda t: len(date_parts(t)) == 3, "cần đủ năm-tháng-ngày, vd 2003-04-15"),
        (
            (
                "entrance",
                "graduation",
                "prev_entrance",
                "prev_graduation",
                "hs_entrance",
                "hs_graduation",
            ),
            date_parts,
            "cần năm-tháng, vd 2028-03",
        ),
        (("zip", "home_zip"), zip_parts, "cần đủ 7 số"),
        (("mobile", "phone", "home_phone"), phone_parts, "cần có dấu gạch, vd 03-0000-0000"),
        (("school_kana", "prev_school_kana"), initial, "cần bắt đầu bằng katakana hoặc hiragana"),
        (("email", "email2"), lambda t: re.fullmatch(r"[^\s@]+@[^\s@]+", t), "không giống email"),
    )
    return {
        key: text
        for keys, check, text in checks
        for key in keys
        if person.get(key, "").strip() and not check(person[key].strip())
    }


def for_page(person: dict[str, str]) -> dict:
    """Dạng register_page.js cần. Mục nào hỏng hoặc trống thì thành rỗng, tức là không điền."""
    get = lambda key: person.get(key, "").strip()  # noqa: E731
    bad = problems(person)

    def address(prefix: str) -> dict:
        found = {k: get(prefix + k) for k in ("pref", "city", "street", "building")}
        return {**found, "zip": zip_parts(get(prefix + "zip"))}

    now = {**address(""), "phone": phone_parts(get("phone")), "mobile": phone_parts(get("mobile"))}
    typed = {**address("home_"), "phone": phone_parts(get("home_phone")), "mobile": []}
    same = get(HOME_SAME) == "1" or (
        bool(typed["zip"]) and all(typed[k] == now[k] for k in address("home_"))
    )
    if get(HOME_SAME) == "1":
        home = now
    else:
        home = typed
    past = {k: get(PAST + k) for k in ("school_type", "school", "faculty", "department")}
    # Học tiếp lên ở cùng trường thì cách đọc tên và nơi đặt trường cũng là một
    stayed = past["school"] and past["school"] == re.sub("(?<=大学)大学院.*", "", get("school"))
    for key in ("school_kana", "school_pref", "founder"):
        past[key] = get(PAST + key) or (get(key) if stayed else "")
    past_kana = past.pop("school_kana")
    past["school_initial"] = initial(past_kana)
    past["school_initial_voiced"] = initial_voiced(past_kana)
    graduate = re.search("大学院|修士|博士", get("school_type")) or "研究科" in get("faculty")
    return {
        "name": [get("family"), get("given")],
        "kana": [katakana(get("family_kana")), katakana(get("given_kana"))],
        "roman": [get("family_roman"), get("given_roman")],
        "dates": {
            k: [] if k in bad else date_parts(get(k))
            for k in ("birth", "entrance", "graduation", "hs_entrance", "hs_graduation")
        },
        "email": "" if "email" in bad else get("email"),
        "email2": "" if "email2" in bad else get("email2"),
        "now": now,
        "home": home,
        "same": same,  # được tick ô "giống 現住所"
        "text": {
            k: get(k)
            for k in ("gender", "nationality", "school_type", "school", "faculty", "department",
                      "lab", "professor", "bunri", "school_pref", "field", "campus", "theme",
                      "research", "hs_name", "job", "founder")
        }
        | {
            "school_initial": initial(get("school_kana")),
            "school_initial_voiced": initial_voiced(get("school_kana")),
            "degree": degree(get("school_type")),
        },
        # 大学院生 còn bị hỏi 出身大学. Với người khác thì 出身大学 chính là trường đang học
        "graduate": bool(graduate),
        "past": {
            "text": past,
            "dates": {
                k: [] if PAST + k in bad else date_parts(get(PAST + k))
                for k in ("entrance", "graduation")
            },
        },
    }  # fmt: skip


def school_words(person: dict[str, str]) -> list[str]:
    keys = ("school", "faculty", "department")
    words = [person.get(prefix + key, "").strip() for prefix in ("", PAST) for key in keys]
    return [re.sub("(?<=大学)大学院.*", "", word) for word in words if len(word) > 2]


TITLES = ("様", "さま", "さん", "殿")
GAPS = ("", " ", "　", "・", ",", ", ")
_KANJI = "〇一二三四五六七八九"
# (năm Tây trước năm thứ nhất, tên, chữ tắt, ngày đầu tiên)
_ERAS = (
    (2018, "令和", "R", (2019, 5, 1)),
    (1988, "平成", "H", (1989, 1, 8)),
    (1925, "昭和", "S", (1926, 12, 25)),
)


def _kanji_number(n: int) -> str:
    """12 -> 十二. Từ 100 trở lên thì viết từng chữ số."""
    if n >= 100:
        return "".join(_KANJI[int(c)] for c in str(n))
    tens, ones = divmod(n, 10)
    ten = {0: "", 1: "十"}.get(tens, _KANJI[tens] + "十")
    return (ten + (_KANJI[ones] if ones else "")) or _KANJI[0]


def _streets(text: str) -> list[str]:
    """Số nhà 1-2-3 còn được viết là 1丁目2番3号, 一丁目二番三号."""
    joint = "(?:丁目|番地の|番地|番|の|-)"
    found = re.fullmatch(
        rf"(.*?)(\d{{1,4}}){joint}(\d{{1,4}})(?:{joint}(\d{{1,4}}))?(?:号|番地?)?",
        unicodedata.normalize("NFKC", text),
    )
    if not found:
        return []
    head, *numbers = found.groups()
    numbers = [int(n) for n in numbers if n]
    words = []
    for style in (str, _kanji_number, lambda n: "".join(_KANJI[int(c)] for c in str(n))):
        a, b, *rest = map(style, numbers)
        words += ["-".join([a, b, *rest]), "の".join([a, b, *rest])]
        if rest:
            words += [f"{a}丁目{b}{mark}{rest[0]}" for mark in ("番", "番地", "番地の", "-", "の")]
        else:
            words += [f"{a}{mark}{b}" for mark in ("丁目", "番", "番地", "番地の")]
    return [head + word for word in words]


def _birth_words(birth: list[int], today: date) -> list[str]:
    y, m, d = birth
    dates = [(f"{y}年", str(y))]
    for before, name, letter, first in _ERAS:
        if tuple(birth) >= first:
            n = y - before
            dates += [(f"{name}{n}年", f"{name}{n}"), (f"{letter}{n}年", f"{letter}{n}")]
            dates += [(f"{name}元年", f"{name}元")] if n == 1 else []
            break
    words = [f"{y}{m:02}{d:02}"]
    for year, short in dates:
        words += [f"{year}{m}月{d}日", f"{year}{m:02}月{d:02}日"]
        words += [f"{short}{s}{m:02}{s}{d:02}" for s in "-/."]
        words += [f"{short}{s}{m}{s}{d}" for s in "-/."]
    age = today.year - y - ((today.month, today.day) < (m, d))
    return words + [f"{age}歳", f"{age}才", f"年齢{age}", f"年齢:{age}", f"年齢 {age}"]


def _lab_words(professor: str, lab: str) -> list[str]:
    """Tên giáo sư và phòng lab đủ để biết là ai. Tên lab đứng một mình có thể là từ thường."""
    words = []
    name = " ".join(unicodedata.normalize("NFKC", professor).split())
    if len(name) >= 2:
        joined = name.replace(" ", "")
        words += [name, joined]
        words += [f"{joined[:i]}{gap}{joined[i:]}" for i in range(1, len(joined)) for gap in " 　"]
        family = name.split(" ")[0] if " " in name else joined[:2]
        if not re.search("[A-Za-z]", family):
            words += [family + end for end in ("先生", "教授", "准教授", "研究室", "研", "ゼミ")]
    if len(core := re.sub("(研究室|ゼミ|研)$", "", lab)) >= 2:
        words += [core + end for end in ("研究室", "ゼミ", "研")]
    return words


def private_words(person: dict[str, str], today: date | None = None) -> list[str]:
    """Những chuỗi phải che trước khi gửi cho AI, ở mọi cách viết hay gặp.

    Chuỗi quá ngắn (tên một chữ Hán, 2 chữ kana...) thì chỉ che khi đứng ngay trước 様, さん, vì che
    mọi chỗ sẽ làm hỏng các từ khác trên trang. Kana nửa giác, hiragana do redact.py lo.
    Không che trường, khoa, tỉnh thành: thông báo tuyển dụng cần những chữ này.
    """
    get = lambda key: person.get(key, "").strip()  # noqa: E731
    words = [get("email"), get("email2")]
    for key in ("mobile", "phone", "home_phone"):
        words += [get(key), _digits(get(key)), "-".join(phone_parts(get(key)))]
        if len(parts := phone_parts(get(key))) == 3:
            a, b, c = parts
            words += [f"{a}({b}){c}", f"({a}){b}-{c}", f"({a}){b}{c}"]
            words += [f"+81{s}{a[1:]}{s}{b}{s}{c}" for s in ("", "-")] + [f"+81-{a[1:]}{b}{c}"]
    for key in ("zip", "home_zip"):
        words += [get(key), _digits(get(key)), "-".join(zip_parts(get(key)))]
    for key, shortest in (("street", 5), ("building", 4)):
        shown = [get(key), get(f"home_{key}")]
        if key == "street":
            shown += [way for street in shown for way in _streets(street)]
        words += [w for w in shown if len(w) >= shortest]
    if len(birth := date_parts(get("birth"))) == 3:
        words += _birth_words(birth, today or date.today())
    words += _lab_words(get("professor"), get("lab"))
    for suffix, shortest in (("", 2), ("_kana", 3), ("_roman", 4)):
        family, given = get(f"family{suffix}"), get(f"given{suffix}")
        if suffix == "_kana":
            family, given = katakana(family), katakana(given)
        if family and given:
            words += [f"{a}{gap}{b}" for a, b in ((family, given), (given, family))
                      for gap in GAPS]  # fmt: skip
        for word in filter(None, (family, given)):
            if len(word) >= shortest:
                words.append(word)
            else:
                words += [f"{word}{gap}{title}" for gap in ("", " ", "　") for title in TITLES]
    return list(dict.fromkeys(w for w in words if len(w) >= 2))
