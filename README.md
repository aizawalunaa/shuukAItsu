# shuukatsu

App desktop trên Windows cho người đang tìm việc ở Nhật (就活). App gom mypage tuyển dụng (新卒採用マイページ) của nhiều công ty vào một chỗ, tự đăng nhập, nhắc hạn chót và nhờ AI tóm tắt thư mới. Giao diện có tiếng Việt, Anh, Nhật.

*A Windows desktop app that gathers the recruiting "mypage" sites of many Japanese companies in one place: it signs in for you, tracks deadlines and lets an AI of your choice summarise new messages. The interface is available in Vietnamese, English and Japanese (Settings).*

> **Đây là project cá nhân**, không có bảo hành hay hỗ trợ, và không liên quan tới công ty hay hệ thống mypage nào. App tự điền mật khẩu và đăng nhập vào tài khoản của bạn, nên hãy đọc điều khoản của từng site trước khi dùng. Hạn chót do AI đọc có thể sai: luôn kiểm tra lại trên mypage.

## Cài đặt

Cần Windows 10 (1809 trở lên) hoặc Windows 11, bản 64-bit.

### Cách 1: file zip, không cần cài gì

Nếu trang **Releases** của repo có file `shuukatsu-…-win64.zip`: tải về, giải nén **cả thư mục**, bấm đúp `shuukatsu.exe`. App chưa có chữ ký số nên Windows có thể cảnh báo, khi đó bấm **Thông tin thêm > Vẫn chạy**.

### Cách 2: chạy từ code

1. Cài [uv](https://docs.astral.sh/uv/) một lần. Mở PowerShell và chạy:

   ```powershell
   winget install --id=astral-sh.uv -e
   ```

2. Tải code: bấm **Code > Download ZIP** rồi giải nén, hoặc dùng `git clone`.
3. Bấm đúp `shuukatsu.bat`. Lần đầu uv tự tải Python và thư viện (vài trăm MB) nên mất vài phút, các lần sau mở ngay.

## Dùng lần đầu

Trang đầu có ba bước:

1. **Danh sách công ty.** Bấm **Thêm công ty** để nhập tay, hoặc **Import từ Excel** ([cách làm file](#file-excel-đầu-vào)).
2. **Mật khẩu.** Nhập cho công ty nào còn thiếu.
3. **AI (không bắt buộc).** Vào **Cài đặt** chọn một trong các cách dưới đây, rồi bấm **Thử AI**. Không có AI thì phần còn lại của app vẫn chạy.

| AI | Cần có |
|---|---|
| Gemini | lệnh `agy` (Antigravity) đã cài và đăng nhập |
| Claude | lệnh `claude` (Claude Code) đã cài và đăng nhập |
| ChatGPT | lệnh `codex` đã cài và đăng nhập |
| API key | key của OpenAI, Gemini, DeepSeek, OpenRouter, hoặc một địa chỉ tương thích OpenAI |

## File Excel đầu vào

Không bắt buộc, chỉ để nhập nhiều công ty một lần. Tạo file `.xlsx` (hoặc `.xlsm`), dòng 1 của **sheet đầu tiên** là tiêu đề, mỗi dòng sau là một công ty:

| Tên công ty | URL mypage | Login ID | Mật khẩu |
|---|---|---|---|
| 株式会社サンプル | https://mypage.example.jp/login | dummy-id-01 | dummy-pass-01 |
| サンプル商事 | https://recruit.example.co.jp/ | dummy-id-02 | dummy-pass-02 |

| Cột | Bắt buộc | Tiêu đề app tự nhận ra |
|---|---|---|
| Tên công ty | có | `Tên công ty`, `Company`, `会社名`, `企業名` |
| URL mypage | nên có | `URL mypage`, `URL`, `Link`, `マイページ` |
| Login ID | nên có | `Login ID`, `ID`, `Account`, `User`, `Tài khoản` |
| Mật khẩu | không | `Mật khẩu`, `Password`, `パスワード` |

Thứ tự cột tùy ý, có thêm cột khác cũng được. Tiêu đề khác, ví dụ `ログインID`, thì bạn tự chọn cột trong hộp thoại hiện ra trước khi nhập.

**Lưu ý khi điền**

- **ID, mật khẩu có số 0 ở đầu:** định dạng cột là **Text** trước khi gõ, nếu không Excel tự bỏ số 0.
- **URL:** dán đủ cả `https://`. Ô có gắn link cũng được.
- **Không dùng công thức:** app đọc chính công thức, không đọc kết quả.
- **Mỗi công ty một tên riêng.** Tên đã có trong app thì app cập nhật công ty đó, ô để trống giữ nguyên dữ liệu cũ. Dòng thiếu tên công ty bị bỏ qua, app báo số dòng.

**Giữ file an toàn:** mật khẩu trong file Excel là chữ thường, ai mở file cũng đọc được. Khi nhập, app cất mật khẩu vào Windows Credential Manager và không sửa file Excel, nên nhập xong hãy **tự xóa cột mật khẩu hoặc xóa cả file**. Đừng đưa file này lên GitHub hay gửi cho ai. Không muốn ghi mật khẩu ra file thì bỏ cột đó, rồi nhập từng công ty trong app.

## App làm được gì

- **Tự đăng nhập** ở AXOL, i-web, SNAR và phần lớn site có form đăng nhập thường. Gặp CAPTCHA, mã xác minh hoặc đăng nhập thất bại thì app dừng để bạn tự làm. Thất bại 2 lần thì app không tự thử nữa.
- **Cập nhật tất cả:** mở mypage của từng công ty, đọc trang đầu và thư chưa đọc, rồi nhờ AI tóm tắt. Thư app mở sẽ thành đã đọc trên mypage.
- **Sự kiện sắp tới, Dashboard:** hạn chót và sự kiện của mọi công ty, lọc theo khối (文系, 理系), nhóm, công ty. Xuất được ra file lịch `.ics` hoặc đưa vào Google Calendar.
- **Kho ES:** lưu 志望動機, ガクチカ theo công ty, có đếm chữ. AI góp ý, rút cho vừa số chữ hoặc soạn nháp.
- **Hồ sơ, Đăng ký mới:** nhập thông tin một lần, app điền giúp form đăng ký mypage. Bạn tự kiểm tra và tự bấm gửi.
- **Hỏi AI, Thao tác:** hỏi về trang đang mở, hoặc bảo AI bấm và điền giúp. Nút gửi, đặt lịch, hủy... chỉ được bấm sau khi bạn bấm **Cho làm**.

| Phím | Việc |
|---|---|
| Ctrl+K | Tìm công ty |
| Ctrl+J | Ẩn hoặc hiện ngăn AI |
| Ctrl+F | Tìm chữ trong trang web đang mở |
| F5 | Tải lại trang web |

App tắt đột ngột hoặc màn hình trắng thì mở ở chế độ an toàn: `.\shuukatsu.bat --safe-mode` (hoặc `.\shuukatsu.exe --safe-mode`).

## Dữ liệu của bạn nằm ở đâu

- **Mật khẩu và API key:** chỉ trong Windows Credential Manager.
- **Danh sách công ty, sự kiện, Kho ES, Hồ sơ, cookie:** trong `C:\Users\<tên>\.shuukatsu` trên máy bạn, không mã hóa. App không có máy chủ riêng.
- **Gửi cho AI bạn đã chọn:** chữ trên trang mypage và câu hỏi của bạn, và bài ES khi bạn nhờ AI ở Kho ES. App che mật khẩu, login ID, họ tên, ngày sinh, email, điện thoại, địa chỉ chi tiết có trong Hồ sơ trước khi gửi. Nội dung khác trên trang vẫn được gửi, và tên quá ngắn có thể không được che hết.
- **File Excel tài khoản:** nhập xong thì nên xóa cột mật khẩu.

Chuyển sang máy khác: xem [docs/portable.md](docs/portable.md).

## Cho người muốn sửa code

```powershell
uv sync
git config core.hooksPath .githooks
uv run pytest -n 8
uv run ruff check
```

Hook pre-commit chặn commit nếu có file Excel, cơ sở dữ liệu, log hoặc chuỗi giống mật khẩu, token. Giá trị giả trong test phải chứa chữ `dummy`. Đặt biến `SHUUKATSU_DATA` sang một thư mục khác để chạy thử mà không đụng dữ liệu thật. Cách đóng gói ở [docs/portable.md](docs/portable.md#đóng-gói).

## Giấy phép

[MIT](LICENSE). Bản đóng gói có kèm Qt và PySide6 (LGPL-3.0) cùng các thư viện khác theo giấy phép riêng của chúng.
