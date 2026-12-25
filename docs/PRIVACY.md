# Privacy: diagnostics and bug reports

[Tiếng Việt](#tiếng-việt) | [English](#english) | [日本語](#日本語)

<!-- Khớp với src/shuukatsu/diagnostics.py và report.py. Sửa bên nào thì sửa cả bên kia, test_diagnostics.py kiểm. -->

## Tiếng Việt

App không tự gửi gì về chẩn đoán lên mạng. Không có máy chủ, không có công cụ theo dõi. Log chẩn đoán mặc định **tắt**, chỉ nằm trên máy bạn, và chỉ ra ngoài khi bạn tự gửi báo lỗi.

### Ghi gì

Chỉ khi bạn đã bật. Mỗi sự kiện có đúng các trường sau:

| Trường | Nội dung |
|---|---|
| `day` | Ngày xảy ra, không có giờ |
| `kind` | Tắt đột ngột (`crash`), lỗi (`error`) hoặc cảnh báo (`warning`) |
| `code` | Mã lỗi trong một danh sách cố định, ví dụ `login_rejected` |
| `system` | Loại hệ thống mypage, không phải công ty: `axol`, `iweb`, `snar`, `generic` |
| `step` | Bước bị hỏng: `login`, `open_page`, `read_mail`, `autofill`, `ai_summary` |
| `retries` | Số lần đã thử lại |
| `error` | Tên loại exception, ví dụ `ValueError`. Không có lời báo lỗi |
| `module`, `function` | Chỗ trong code của app |
| `stack` | Các chỗ trong code dẫn tới lỗi: tên module, số dòng, tên hàm. Không có đường dẫn file, không có giá trị biến |
| `app`, `windows`, `python`, `qt` | Phiên bản của app, Windows, Python và Qt |

Số liệu cộng dồn theo ngày, cho mỗi loại hệ thống và mỗi bước: số lần chạy (`runs`), thành công (`ok`), lỗi (`failed`), thời gian trung bình (`average`) và lâu nhất (`longest`) tính bằng giây. Số lần được làm tròn xuống một trong các mức 1, 3, 10, 30, 100, 300, 1000, để không ai suy ra được bạn có bao nhiêu công ty.

Các sự kiện giống hệt nhau trong một ngày chỉ ghi một lần.

### Không ghi gì

- Tên công ty, địa chỉ hay tên miền của mypage, số lượng, danh sách và thứ tự công ty
- Tiêu đề và nội dung thư, nội dung trang web, ES, Hồ sơ
- Login ID, mật khẩu, cookie, token
- Câu gửi cho AI, câu trả lời của AI, bạn đang dùng AI nào
- Lời báo lỗi của exception, của Qt và của trang web
- Tên người dùng Windows. Đường dẫn không được ghi, nếu lọt vào thì thay bằng `%USERPROFILE%`

### Lưu ở đâu, bao lâu

Trong `C:\Users\<tên>\.shuukatsu\logs`: `events.jsonl`, `events-old.jsonl` (sự kiện) và `daily.json` (số liệu). Tất cả tối đa 5 MB, đầy thì bỏ phần cũ nhất. Quá 30 ngày thì app tự xóa ở lần mở kế tiếp. File `diagnostics.json` ở thư mục cha chỉ nhớ đang bật hay tắt, và có phải hỏi về lần tắt đột ngột trước không.

### Tắt và xóa

**Cài đặt > Chẩn đoán**. Tắt thì app ngừng ghi ngay. **Xem log** hiện đúng những gì trong file (file quá dài thì chỉ 300 dòng cuối). **Xóa log** xóa mọi file trong thư mục `logs`, kể cả log của các bản app cũ.

### Báo lỗi trên GitHub là công khai

App soạn một bản tóm tắt từ log của 7 ngày gần nhất, cho bạn xem và sửa, rồi mở trình duyệt tới trang tạo issue của project trên GitHub với nội dung đó. Mở trang là nội dung đã nằm trong địa chỉ gửi tới GitHub, và trong lịch sử của trình duyệt. Issue chỉ được đăng khi bạn bấm Submit. **Issue là công khai: ai cũng đọc được, kèm tên tài khoản GitHub của bạn.** Xóa hoặc sửa sau đó thì người khác vẫn có thể đã đọc hoặc đã lưu.

### Không thuộc phần chẩn đoán

App vẫn lưu dữ liệu để chạy (danh sách công ty, tóm tắt, phiên đăng nhập, bản sao lưu) trong `.shuukatsu`, và khung các trang đã đọc trong thư mục `scan` để sửa lỗi đọc trang. Các phần này có thể có tên công ty. Chúng không bao giờ vào log hay bản báo lỗi, nên đừng tự đính kèm chúng vào issue. Khi bạn nhờ AI tóm tắt, chữ trên trang được lọc rồi gửi cho AI bạn đã chọn, đó là việc riêng, không liên quan tới log.

## English

The app never sends diagnostics over the network by itself. There is no server and no tracking tool. The diagnostic log is **off** by default, stays on your computer, and leaves it only if you submit a bug report yourself.

### What is recorded

Only after you turn it on. Each event has exactly these fields:

| Field | Content |
|---|---|
| `day` | The date, without the time |
| `kind` | Sudden end (`crash`), `error` or `warning` |
| `code` | An error code from a fixed list, for example `login_rejected` |
| `system` | The kind of mypage system, not the company: `axol`, `iweb`, `snar`, `generic` |
| `step` | The step that failed: `login`, `open_page`, `read_mail`, `autofill`, `ai_summary` |
| `retries` | How many times it was retried |
| `error` | The type of the exception, for example `ValueError`. Never its message |
| `module`, `function` | The place in the app's code |
| `stack` | The places in the code that led to the error: module name, line number, function name. No file paths and no variable values |
| `app`, `windows`, `python`, `qt` | Versions of the app, Windows, Python and Qt |

Daily totals for each kind of system and each step: number of runs (`runs`), successes (`ok`), failures (`failed`), and the `average` and `longest` time in seconds. Counts are rounded down to 1, 3, 10, 30, 100, 300 or 1000, so that nobody can work out how many companies you have.

Identical events on the same day are written once.

### What is never recorded

- Company names, mypage addresses or domains, the number, list or order of your companies
- Titles and text of messages, page content, entry sheets, your profile
- Login IDs, passwords, cookies, tokens
- Text sent to the AI, its answers, and which AI you use
- Messages of exceptions, of Qt and of web pages
- Your Windows user name. Paths are not recorded, and if one slips in it becomes `%USERPROFILE%`

### Where it is kept, and for how long

In `C:\Users\<name>\.shuukatsu\logs`: `events.jsonl`, `events-old.jsonl` (events) and `daily.json` (totals). At most 5 MB together, the oldest part is dropped when full. Anything older than 30 days is deleted the next time the app starts. The file `diagnostics.json` in the parent folder only remembers whether the log is on, and whether to ask about the last sudden end.

### How to turn it off and delete it

**Settings > Diagnostics**. Turning it off stops recording at once. **View log** shows exactly what is in the files (only the last 300 lines of a long file). **Delete log** deletes every file in the `logs` folder, including logs of older versions of the app.

### Reports on GitHub are public

The app drafts a summary from the log of the last 7 days, lets you read and edit it, then opens your browser at the project's new issue page on GitHub with that text. Opening the page already sends the text to GitHub as part of the address, and it stays in your browser history. The issue is posted only when you press Submit. **Issues are public: anyone can read them, together with your GitHub account name.** If you delete or edit one later, others may already have read or saved it.

### Not part of diagnostics

The app also keeps the data it needs to work (companies, summaries, login sessions, backups) in `.shuukatsu`, and the structure of pages it has read in the `scan` folder, to help fix page reading. These can contain company names. They never go into the log or a report, so do not attach them to an issue. When you ask the AI for a summary, page text is filtered and sent to the AI you chose. That is separate from the log.

## 日本語

アプリが診断情報を勝手に送信することはありません。サーバーも追跡ツールもありません。診断ログは初期設定で**オフ**です。パソコンの中にだけ保存され、自分で不具合を報告したときだけ外に出ます。

### 記録するもの

オンにしたときだけ記録します。1件ごとの項目は次のとおりです。

| 項目 | 内容 |
|---|---|
| `day` | 日付のみ。時刻は記録しません |
| `kind` | 突然の終了 (`crash`)、エラー (`error`)、警告 (`warning`) |
| `code` | 決まった一覧の中のエラーコード。例: `login_rejected` |
| `system` | マイページのシステムの種類。企業ではありません: `axol`, `iweb`, `snar`, `generic` |
| `step` | 失敗した手順: `login`, `open_page`, `read_mail`, `autofill`, `ai_summary` |
| `retries` | 再試行した回数 |
| `error` | 例外の種類の名前。例: `ValueError`。メッセージは記録しません |
| `module`, `function` | アプリのコード内の位置 |
| `stack` | エラーに至ったコード内の位置: モジュール名、行番号、関数名。ファイルのパスや変数の値は含みません |
| `app`, `windows`, `python`, `qt` | アプリ、Windows、Python、Qtのバージョン |

システムの種類と手順ごとの1日の集計: 実行回数 (`runs`)、成功 (`ok`)、失敗 (`failed`)、平均時間 (`average`) と最長時間 (`longest`) (秒)。回数は1、3、10、30、100、300、1000のいずれかに切り下げるので、登録した企業の数は分かりません。

同じ日にまったく同じ内容が起きた場合は、1回だけ記録します。

### 記録しないもの

- 企業名、マイページのURLやドメイン、企業の数、一覧、順番
- メールの件名と本文、Webページの内容、ES、プロフィール
- ログインID、パスワード、Cookie、トークン
- AIに送った文、AIの回答、どのAIを使っているか
- 例外、Qt、Webページが出したメッセージ
- Windowsのユーザー名。パスは記録せず、万一入った場合は`%USERPROFILE%`に置き換えます

### 保存場所と期間

`C:\Users\<名前>\.shuukatsu\logs`の中の`events.jsonl`、`events-old.jsonl` (出来事) と`daily.json` (集計) です。合計で最大5 MB、いっぱいになると古い部分から消えます。30 日を過ぎたものは、次にアプリを開いたときに自動で消えます。親フォルダの`diagnostics.json`には、オンかオフか、前回の突然の終了について確認するかどうかだけを保存します。

### オフにする、削除する

**設定 > 診断**で操作します。オフにするとすぐに記録が止まります。**ログを見る**ではファイルの内容をそのまま表示します (長い場合は最後の300行のみ)。**ログを削除**では、古いバージョンのログも含めて`logs`フォルダのファイルをすべて削除します。

### GitHubでの報告は公開されます

アプリは直近7日間のログから要約を作り、確認と編集のあと、その内容を入れた状態でGitHubのIssue作成ページをブラウザで開きます。ページを開いた時点で、内容はURLの一部としてGitHubに送られ、ブラウザの履歴にも残ります。投稿されるのは、自分でSubmitを押したときだけです。**Issueは公開され、GitHubのアカウント名とともに誰でも読めます。** あとで削除や編集をしても、すでに読まれたり保存されたりしている可能性があります。

### 診断とは別のもの

アプリは動作に必要なデータ (企業の一覧、要約、ログイン状態、バックアップ) を`.shuukatsu`に、読み取ったページの構造を修正用に`scan`フォルダに保存します。これらには企業名が含まれることがあります。ログや報告に入ることはないので、Issueに添付しないでください。AIに要約を頼むと、ページの文字を伏せ字処理したうえで選んだAIに送ります。これはログとは別の動作です。
