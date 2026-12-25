"""Chụp ảnh cho README: app thật, còn công ty, mypage, thư, hồ sơ, keyring và AI đều là giả.

    uv run --with psutil python scripts/shoot_readme.py            cả ba ngôn ngữ
    uv run --with psutil python scripts/shoot_readme.py --lang ja  một ngôn ngữ

Ảnh nằm ở docs/assets/screenshots/<ngôn ngữ>/. Mọi tên miền trỏ về máy chủ giả trên máy này, thư mục
dữ liệu là thư mục tạm, nên không đụng tới dữ liệu thật. Ngày tháng tính từ hôm chạy script.
Chạy lại xong vẫn phải mở từng ảnh ra xem trước khi commit.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

from measure import Site

ROOT = Path(__file__).parent.parent
OUT = ROOT / "docs" / "assets" / "screenshots"
LANGUAGES = ("en", "ja", "vi")
SIZE, SCALE = (1280, 800), "1.5"
SHOWN_FOLDER = r"D:\shuukatsu"  # thay cho đường dẫn thư mục tạm ở trang Cài đặt
FORM = ROOT / "tests" / "fixtures" / "register" / "table.html"

COMPANIES = (
    "サンプル商事株式会社",
    "ダミー電機株式会社",
    "見本ソフトウェア株式会社",
    "株式会社架空食品",
    "ダミー物流株式会社",
    "サンプル製作所",
    "見本銀行",
    "架空デザイン株式会社",
)
PERSON = {
    "family": "見本",
    "given": "花子",
    "family_kana": "ミホン",
    "given_kana": "ハナコ",
    "birth": "2003-04-15",
    "gender": "女性",
    "email": "dummy@example.jp",
    "mobile": "090-0000-0000",
    "zip": "100-0001",
    "pref": "東京都",
    "city": "千代田区",
    "street": "見本町1-2-3",
    "building": "ダミー荘101",
    "home_same": "1",
    "school_type": "大学",
    "school": "見本大学",
    "graduation": "2028-03",
}


# --- ngày giả ---
def workday(offset: int) -> date:
    """Bỏ cuối tuần và 年末年始, vì không công ty Nhật nào hẹn phỏng vấn những ngày đó."""
    day = date.today() + timedelta(days=offset)
    while day.weekday() >= 5 or (day.month, day.day) >= (12, 29) or (day.month, day.day) <= (1, 3):
        day += timedelta(days=1)
    return day


def kanji(day: date) -> str:
    return f"{day.year}年{day.month}月{day.day}日({'月火水木金土日'[day.weekday()]})"


ES, SEMINAR, TEST, TALK = workday(3), workday(10), workday(13), workday(20)

# (công ty, loại, ngày, giờ, khối, nhóm, câu gốc, (en, ja, vi))
EVENTS = (
    (0, "deadline", ES, "23:59", "", "senko", f"エントリーシート提出締切：{kanji(ES)} 23:59",
     ("Submit the entry sheet", "エントリーシート提出", "Nộp entry sheet")),
    (0, "event", SEMINAR, "13:00", "", "seminar", f"オンライン会社説明会：{kanji(SEMINAR)} 13:00",
     ("Online company seminar", "オンライン会社説明会", "Buổi giới thiệu công ty online")),
    (0, "deadline", TEST, "17:00", "", "senko", f"Webテスト受検期限：{kanji(TEST)} 17:00",
     ("Take the web test", "Webテスト受検", "Làm Web test")),
    (0, "selection", TALK, "10:30", "", "senko", f"一次面接：{kanji(TALK)} 10:30",
     ("First interview, online", "一次面接（オンライン）", "Phỏng vấn vòng 1, online")),
    (1, "deadline", workday(1), "12:00", "ri", "intern", "冬期インターンシップ 応募締切",
     ("Apply for the winter internship", "冬期インターンシップ応募", "Đăng ký intern mùa đông")),
    (1, "event", workday(24), "09:00", "ri", "intern", "技術系インターンシップ 5days",
     ("5-day engineering internship", "技術系インターンシップ 5days", "Intern kỹ thuật 5 ngày")),
    (2, "selection", workday(11), "15:00", "", "senko", "二次面接",
     ("Second interview", "二次面接", "Phỏng vấn vòng 2")),
    (2, "event", workday(15), "18:00", "", "seminar", "社員座談会",
     ("Meet the engineers", "社員座談会", "Giao lưu với nhân viên")),
    (3, "deadline", workday(9), "23:59", "bun", "senko", "ES提出締切",
     ("Submit the entry sheet", "エントリーシート提出", "Nộp entry sheet")),
    (3, "event", workday(17), "14:00", "", "seminar", "工場見学会",
     ("Factory tour", "工場見学会", "Tham quan nhà máy")),
    (4, "event", workday(6), "11:00", "", "seminar", "業界研究セミナー",
     ("Industry seminar", "業界研究セミナー", "Seminar tìm hiểu ngành")),
    (5, "deadline", workday(13), "23:59", "ri", "senko", "適性検査 受検期限",
     ("Take the aptitude test", "適性検査の受検", "Làm bài test năng lực")),
    (6, "deadline", workday(21), "23:59", "bun", "intern", "1day仕事体験 応募締切",
     ("Apply for the 1-day work trial", "1day仕事体験 応募", "Đăng ký trải nghiệm 1 ngày")),
    (7, "selection", workday(27), "16:00", "", "senko", "最終面接",
     ("Final interview", "最終面接", "Phỏng vấn cuối")),
)  # fmt: skip
STAGES = ("es", "entry", "interview", "es", "entry", "test", "entry", "interview")

TEXT = {
    "en": {
        "folders": ("First choice", "Still looking"),
        "news": ("The web test opened, with instructions attached.",
                 "Seminar seats were added for the 13:00 session."),
        "todo": ("Attach a photo before sending the entry sheet", "Book a seat for the seminar"),
        "status": "Main selection open",
        "ask": "What should I do first?",
        "answer": (
            "Two things on this page:\n\n"
            "- **Entry sheet**, due {es} at 23:59. A photo is required.\n"
            "- **Seat for the online seminar** on {seminar} at 13:00. Seats go in booking "
            "order.\n\n"
            "The web test can wait: it closes on {test} at 17:00."
        ),
        "note": "Applying for the planning track",
    },
    "ja": {
        "folders": ("第一志望群", "検討中"),
        "news": ("Webテストの受検案内が届きました。", "13:00の説明会に追加席が出ました。"),
        "todo": ("エントリーシートに証明写真を添付する", "説明会の席を予約する"),
        "status": "本選考受付中",
        "ask": "まず何をすればいい？",
        "answer": (
            "このページでは2つあります。\n\n"
            "- **エントリーシート提出**：{es} 23:59締切。証明写真が必要です。\n"
            "- **オンライン説明会の予約**：{seminar} 13:00開始。先着順です。\n\n"
            "Webテストは{test} 17:00までなので、その後でも間に合います。"
        ),
        "note": "企画職で応募予定",
    },
    "vi": {
        "folders": ("Muốn vào nhất", "Đang xem"),
        "news": ("Đã mở Web test, có kèm hướng dẫn làm bài.",
                 "Buổi giới thiệu 13:00 có thêm chỗ."),
        "todo": ("Đính kèm ảnh thẻ trước khi gửi entry sheet", "Giữ chỗ buổi giới thiệu"),
        "status": "Đang nhận 本選考",
        "ask": "Mình nên làm gì trước?",
        "answer": (
            "Trên trang này có hai việc:\n\n"
            "- **Entry sheet**, hạn {es} 23:59. Phải có ảnh thẻ.\n"
            "- **Giữ chỗ buổi giới thiệu online** ngày {seminar} 13:00. Ai đăng ký trước được "
            "trước.\n\n"
            "Web test chưa gấp: {test} 17:00 mới hết hạn."
        ),
        "note": "Định nộp khối planning",
    },
}  # fmt: skip

ANSWERS = (
    (None, "学生時代に力を入れたこと（ガクチカ）", 400,
     "大学祭の模擬店で会計を担当し、赤字続きだった運営を立て直しました。過去3年分の記録を見直すと、"
     "材料の仕入れすぎが原因だと分かりました。そこで前日の来場者数から翌日の仕入れ量を決める表を作り、"
     "毎晩メンバーと確認しました。最初は手間だと反対されましたが、1日目の廃棄が半分になった結果を"
     "見せると、全員が協力してくれました。最終的に4年ぶりの黒字となり、数字を共有して人を動かす"
     "大切さを学びました。"),
    (None, "自己PR", 300,
     "私の強みは、分からないことをそのままにしない粘り強さです。留学生の友人と始めた勉強会では、"
     "質問を必ず翌週までに調べて共有し、2年間で延べ80回続けました。"),
    (0, "志望動機", 400,
     "貴社の説明会で、現場の声から新しい商品を作る姿勢に惹かれました。"),
    (2, "開発経験について教えてください", 200,
     "サークルの出席管理アプリを3人で作り、いまも60人が使っています。"),
)  # fmt: skip


# --- mypage giả ---
STYLE = """
body{margin:0;background:#f4f6f9;color:#26323f;
font:15px/1.75 "Yu Gothic UI","Noto Sans JP",sans-serif}
header{background:#1f4e79;color:#fff;padding:14px 32px;display:flex;justify-content:space-between}
header b{font-size:18px} header a{color:#dbe7f3}
nav{background:#fff;border-bottom:1px solid #d5dde6;padding:0 32px;display:flex;gap:28px}
nav a{padding:12px 0;color:#1f4e79;text-decoration:none}
main{max-width:880px;margin:24px auto;padding:0 24px}
section{background:#fff;border:1px solid #d5dde6;border-radius:4px;padding:16px 24px;
margin:0 0 18px}
h1{font-size:20px;margin:0 0 14px} h2{font-size:16px;margin:4px 0 10px;color:#1f4e79}
table{border-collapse:collapse;width:100%} td,th{border-bottom:1px solid #e3e8ee;padding:9px 8px;
text-align:left;font-weight:400} th{color:#5a6876;white-space:nowrap}
ul{margin:0;padding-left:20px} a{color:#1b65a7}
button,input[type=submit]{background:#1f4e79;color:#fff;border:0;border-radius:3px;padding:8px 20px;
font:inherit;margin:10px 8px 0 0} td input,td select{font:inherit;padding:3px 6px}
td input:not([type]){width:104px} form button{background:#e8edf3;color:#26323f;margin:0 0 0 8px;
padding:3px 12px}
"""
MAILS = (
    ("未読", 0, "10:00", "【重要】エントリーシート提出のご案内"),
    ("未読", 0, "09:12", "Webテスト受検方法について"),
    ("未読", 2, "18:30", "オンライン会社説明会 追加席のお知らせ"),
    ("既読", 6, "11:05", "一次面接の日程について"),
    ("既読", 9, "15:40", "社員インタビューを公開しました"),
    ("既読", 14, "09:00", "マイページご登録ありがとうございます"),
)


def body(title: str, inside: str) -> str:
    return (
        f'<!DOCTYPE html><html lang="ja"><meta charset="utf-8"><title>{title}</title>'
        f"<style>{STYLE}</style><header><b>{COMPANIES[0]} マイページ</b>"
        '<a href="/logout">ログアウト</a></header><nav><a href="/">トップ</a>'
        '<a href="/mails">受信箱</a><a href="/es">エントリーシート</a><a href="/seminar">説明会</a>'
        f"</nav><main>{inside}</main></html>"
    )


class PrettySite(Site):
    """Cùng máy chủ với measure.py, khác nội dung trang."""

    def answer(self, request, logged_in: bool = False) -> None:
        if request.path.startswith("/entry"):  # form đăng ký, chưa đăng nhập cũng mở được
            form = FORM.read_text(encoding="utf-8").partition("<h1>")[2]
            head, _, _ = body("会員登録", "").partition("<header>")
            form = form.replace("</html>", "")
            page = f"{head}<header><b>ダミー証券 新卒採用</b></header><main><section><h1>{form}"
            self._send(request, page.encode(), "text/html; charset=utf-8", "no-store")
            return
        super().answer(request, logged_in)

    def _page(self, path: str, _query: str) -> str:
        if path == "/mails":
            rows = "".join(
                f"<tr><td>{state}</td><td>{date.today() - timedelta(days=ago):%Y/%m/%d} {time}</td>"
                f'<td><a href="/mail?id={i}">{title}</a></td></tr>'
                for i, (state, ago, time, title) in enumerate(MAILS)
            )
            table = f"<table><tr><th>状態</th><th>受信日時</th><th>件名</th></tr>{rows}</table>"
            return body("受信箱", f"<section><h1>受信箱</h1>{table}</section>")
        return body("マイページ", "".join(self._top()))

    @staticmethod
    def _top():
        yield "<h1>見本 花子 さん</h1>"
        yield (
            "<section><h2>お知らせ</h2><ul><li>Webテストの受検案内を送付しました</li>"
            "<li>オンライン会社説明会（13:00）に追加席を設けました</li></ul></section>"
        )
        yield (
            f"<section><h2>エントリーシート</h2><p>{EVENTS[0][6]}<br>証明写真の添付が必要です。</p>"
            "<button>入力する</button></section>"
        )
        rows = "".join(
            f"<tr><td>{EVENTS[i][6]}</td><td>{note}</td></tr>"
            for i, note in ((1, "先着順、要予約"), (2, "所要約60分"), (3, "Zoom"))
        )
        table = f"<table>{rows}</table><button>予約する</button>"
        yield f"<section><h2>今後の予定</h2>{table}</section>"


# --- dữ liệu giả ---
def seed(folder: Path, language: str) -> None:
    os.environ["SHUUKATSU_DATA"] = str(folder)
    from shuukatsu import diagnostics, digest, i18n, person
    from shuukatsu.paths import DB_NAME, data_dir
    from shuukatsu.store import Event, Store

    words, index = TEXT[language], LANGUAGES.index(language)
    diagnostics.turn(False)  # đã hỏi rồi, để khung hỏi không che màn hình
    i18n.choose(language)
    store = Store(data_dir() / DB_NAME)
    for key, value in {"language": language, "theme": "light", "setup": "done"}.items():
        store.set_setting(key, value)
    store.set_setting("ai_open", "0")

    ids = [
        store.add(n, f"https://c{i}.example.jp/", "dummy-id-77") for i, n in enumerate(COMPANIES)
    ]
    for company, kind, day, time, track, topic, quote, titles in EVENTS:
        event = Event(kind, f"{day}", time, titles[index], quote, track=track, topic=topic)
        store.add_events(ids[company], [event])
    for account_id, stage in zip(ids, STAGES, strict=True):
        store.set_stage(account_id, stage)
        store.update(account_id, status_bun=words["status"], status_ri=words["status"])
    store.update(ids[0], favorite=True, note=words["note"])
    store.save_folder(None, words["folders"][0], {ids[0], ids[1], ids[2]})
    store.save_folder(None, words["folders"][1], {ids[3], ids[4], ids[5]})

    # Đi qua đúng bước kiểm bằng chứng của app, nên ảnh là thứ app thật sự vẽ ra
    top = "\n".join(PrettySite._top())
    found = {
        "tin_moi": [{"y": text, "khoi": digest.BOTH} for text in words["news"]],
        "su_kien": [
            {"loai": kind, "ngay": f"{day}", "gio": time, "nhom": topic, "khoi": digest.BOTH,
             "viec": titles[index], "goc": quote}
            for company, kind, day, time, _, topic, quote, titles in EVENTS if company == 0
        ],
        "viec_can_lam": [
            {"viec": words["todo"][0], "goc": "証明写真の添付が必要です", "khoi": digest.BOTH},
            {"viec": words["todo"][1], "goc": "先着順、要予約", "khoi": digest.BOTH},
        ],
        "buoc": "es", "buoc_goc": "エントリーシート",
        "tinh_trang": {"bun": "", "ri": ""},
    }  # fmt: skip
    checked = digest.check(found, {"t1": top}, date.today())
    data = json.dumps(checked, ensure_ascii=False)
    store.add_summary(ids[0], "マイページ", "AI", digest.render(checked), data)
    chat = store.add_chat(ids[0], words["ask"])
    days = {"es": ES, "seminar": SEMINAR, "test": TEST}
    days = {name: i18n.full_day(day) for name, day in days.items()}
    store.add_chat_message(chat, "user", words["ask"])
    store.add_chat_message(chat, "ai", words["answer"].format(**days))

    for company, topic, limit, text in ANSWERS:
        store.save_answer(None, None if company is None else ids[company], topic, text, limit)
    person.save(store, PERSON)
    store.close()


# --- tiến trình con: chính app ---
def child(out: Path) -> int:
    import keyring
    import keyring.backend
    from PySide6.QtCore import QTimer, QUrl

    class Memory(keyring.backend.KeyringBackend):
        priority = 1

        def get_password(self, _service, _name):
            return "dummy-secret-77"

        def set_password(self, *_args):
            pass

        def delete_password(self, *_args):
            pass

    keyring.set_keyring(Memory())
    from shuukatsu import __main__ as app
    from shuukatsu.ui import ai_job
    from shuukatsu.ui.preferences import Preferences

    class NoAI:
        label = "AI"

        def ask(self, _prompt, _runner):
            raise RuntimeError("không gọi AI thật khi chụp ảnh")

    ai_job.make_provider = lambda *_: NoAI()
    Preferences.load_models = lambda _self: None  # không gọi CLI của AI trên máy
    real_snapshot = Preferences.snapshot
    Preferences.snapshot = lambda self: real_snapshot(self) | {"folder": SHOWN_FOLDER}
    real_window = app.ShellWindow

    def make(store):
        window = real_window(store)
        window.resize(*SIZE)
        steps = run(window, store)

        def advance() -> None:
            wait = next(steps, None)
            if wait is None:
                window.close()
            else:
                QTimer.singleShot(int(wait * 1000), advance)

        QTimer.singleShot(3000, advance)
        return window

    def run(window, store):
        def shoot(name: str) -> None:
            window.grab().save(str(out / f"{name}.png"))
            print(name, flush=True)

        first = store.find(COMPANIES[0]).id
        for page, name in (("home", "events"), ("dashboard", "dashboard")):
            window.show_page(page)
            yield 1.5
            shoot(name)
        window.show_page("answers")
        yield 0.5
        window._open_answer(next(a.id for a in store.answers() if len(a.text) > 150))
        yield 1.2
        shoot("es")
        window.show_page("settings")
        yield 1.5
        shoot("settings")
        window.show_company(first)
        yield 1.5
        shoot("company")
        window.open_account(first)
        yield 6
        window.set_chat(True)
        yield 1.5
        shoot("mypage")
        window.set_chat(False)
        yield 0.5
        window._current.view.load(QUrl("https://c0.example.jp/mails"))
        yield 3
        shoot("mail")
        window.show_page("register")
        yield 0.5
        window._register("ダミー証券", "https://new.example.jp/entry")
        yield 5
        shoot("register")
        window.prefs.set("theme", "dark")
        window.show_page("dashboard")
        yield 1.5
        shoot("dark")

    app.ShellWindow = make
    sys.argv = ["shuukatsu"]
    return app.main()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lang", choices=LANGUAGES, action="append")
    parser.add_argument("--child", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        return child(args.child)

    site, languages = PrettySite(), args.lang or LANGUAGES
    with tempfile.TemporaryDirectory(prefix="shoot-", ignore_cleanup_errors=True) as tmp:
        apps = {}
        for language in languages:
            folder, out = Path(tmp, language), OUT / language
            folder.mkdir()
            out.mkdir(parents=True, exist_ok=True)
            seed(folder, language)
            env = os.environ | {
                "SHUUKATSU_DATA": str(folder),
                "QT_SCALE_FACTOR": SCALE,
                "QTWEBENGINE_CHROMIUM_FLAGS": (
                    f'--host-resolver-rules="MAP * 127.0.0.1:{site.port}" '
                    f"--ignore-certificate-errors-spki-list={site.spki}"
                ),
            }
            apps[language] = subprocess.Popen(
                [sys.executable, __file__, "--child", str(out)],
                env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                encoding="utf-8", errors="replace",
            )  # fmt: skip
        for language, app in apps.items():  # chụp cùng lúc, mỗi app một thư mục dữ liệu
            shots, errors = app.communicate(timeout=120)
            print(language, "mã thoát", app.returncode, shots.split(), errors[-1500:])
    return max(app.returncode for app in apps.values())


if __name__ == "__main__":
    sys.exit(main())
