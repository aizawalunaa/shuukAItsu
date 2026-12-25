[English](README.md) · [日本語](README.ja.md) · Tiếng Việt

# shuukAItsu

**Đi xin việc các công ty nhật này cứ tạo tạo mypage mệt vcb. nhân dịp claude x2 đợt giáng sinh, tôi đã vibecode ra con app này**

**Mọi mypage 就活 trong một cửa sổ. Mọi hạn chót trên một trang.**

[Tải về](https://github.com/aizawalunaa/shuukAItsu/releases/latest) · [Tính năng](#tính-năng) · [Cài đặt](#cài-đặt) · [Báo lỗi](https://github.com/aizawalunaa/shuukAItsu/issues/new/choose)

![shuukAItsu: bên trái là danh sách công ty, bên phải là dòng thời gian 6 tuần với hạn chót và lịch phỏng vấn](docs/assets/banner.png)

Đi 就活 thì mỗi công ty là một mypage: thêm một ID, một mật khẩu, một hộp thư nữa để hạn nộp ES trốn vào. shuukAItsu là app Windows gom tất cả về một chỗ, tự đăng nhập, rồi nhờ AI đọc phần tiếng Nhật để bạn biết phải làm gì, trước ngày nào.

App có tiếng Việt, tiếng Anh và tiếng Nhật. App lo phần đọc. Bạn lo phần ứng tuyển.

> Đây là project cá nhân, không có bảo hành, không liên quan tới công ty hay hệ thống mypage nào. App đăng nhập vào tài khoản thay bạn, nên hãy đọc điều khoản của từng site trước. Hạn chót do AI đọc có thể sai: luôn kiểm tra lại trên mypage.

## Tính năng

- **Bấm một cái là vào.** Chọn công ty, mypage thật mở ngay trong app, ID và mật khẩu đã điền, nút đăng nhập đã bấm. Mỗi công ty có cookie riêng nên các phiên không lẫn vào nhau.
- **Cập nhật tất cả.** Một nút đi qua các công ty, đọc trang đầu và tối đa 10 thư mới mỗi nơi. Chỗ nào có thay đổi thì mới nhờ AI tóm tắt.
- **Ngày nào cũng được kiểm lại.** Mỗi ngày AI tìm ra đều được so với câu gốc tiếng Nhật. Không khớp thì app ghi "Chưa chắc", không làm bộ như đúng.
- **Dashboard cho cả mùa.** 6 tuần trên một dòng thời gian, lọc theo 文系 hoặc 理系, intern, 選考 hoặc 説明会. Đưa từng sự kiện sang Google Calendar, hoặc xuất tất cả ra `.ics`.
- **Hỏi ngay trên trang.** "Mình nên làm gì trước?" hỏi được về trang đang mở, về một công ty hoặc về tất cả. Ở chế độ Thao tác, AI mở link và điền ô giúp bạn.
- **Kho ES.** Cất 志望動機, ガクチカ một chỗ, có đếm chữ. AI gợi ý sửa, rút cho vừa số chữ hoặc soạn nháp.
- **Đăng ký mà không phải gõ lại.** Dán link プレエントリー, app điền form theo Hồ sơ. Viền xanh là xong, viền cam là phần của bạn.
- **Nút quan trọng thì để bạn.** App không bao giờ lén bấm 提出, 予約 hay 辞退. Ở chế độ Thao tác, app dừng lại chờ bạn bấm Cho làm.

## Ảnh màn hình

Công ty, thư và người trong ảnh đều là giả.

| ![Sự kiện sắp tới](docs/assets/screenshots/vi/events.png) | ![Dashboard](docs/assets/screenshots/vi/dashboard.png) | ![Công ty](docs/assets/screenshots/vi/company.png) |
|---|---|---|
| **Sự kiện sắp tới**<br>Việc gấp nằm trên cùng. | **Dashboard**<br>Nhìn một lần thấy 6 tuần. | **Công ty**<br>Bước tuyển chọn, ngày, tóm tắt. |
| ![Mypage và AI](docs/assets/screenshots/vi/mypage.png) | ![Hộp thư](docs/assets/screenshots/vi/mail.png) | ![Đăng ký mới](docs/assets/screenshots/vi/register.png) |
| **Mypage và AI**<br>Trang thật, hỏi ngay tại chỗ. | **Hộp thư**<br>Đã đăng nhập, chỉ việc đọc. | **Đăng ký mới**<br>Form đã điền sẵn. |
| ![Kho ES](docs/assets/screenshots/vi/es.png) | ![Cài đặt](docs/assets/screenshots/vi/settings.png) | ![Màu tối](docs/assets/screenshots/vi/dark.png) |
| **Kho ES**<br>Viết một lần, dùng nhiều lần. | **Cài đặt**<br>Chọn ngôn ngữ, chọn AI. | **Màu tối**<br>Cho những hạn chót 23:59. |

## App chạy thế nào

1. **Thêm công ty.** Gõ tay, nhập danh sách từ Excel, hoặc dán link ở trang Đăng ký mới.
2. **Bấm vào một công ty.** App điền form và đăng nhập. Gặp CAPTCHA, mã xác minh hoặc đăng nhập thất bại thì app dừng, nhường bạn. Thất bại 2 lần thì app không thử nữa.
3. **Bấm Cập nhật tất cả.** App mở tối đa hai công ty cùng lúc, chỉ bấm nút đăng nhập, link hộp thư và tiêu đề thư. Thư app mở sẽ thành đã đọc trên mypage.
4. **Đọc tóm tắt.** Tin mới, hạn chót, việc cần làm bằng ngôn ngữ của bạn, cạnh mỗi ngày là câu gốc tiếng Nhật.
5. **Ứng tuyển.** Phần này vẫn là của bạn.

App không chạy nền, không chạy theo lịch. Tắt cửa sổ là tắt hẳn. Từng nút và phím tắt có trong [hướng dẫn](docs/guide.vi.md).

## Mypage được hỗ trợ

App chạy trơn tru nhất ở **AXOL** và **i-web**. SNAR cũng dùng được nhưng chưa trơn tru lắm.

| Hệ thống | Địa chỉ có dạng | App làm được gì |
|---|---|---|
| AXOL | `axol.jp` | Tự đăng nhập. Lần đầu bạn tự bấm 規約に同意してログイン, từ lần sau app bấm. |
| i-web | `mypage.*.i-webs.jp`, `*.i-web.jpn.com` | Tự đăng nhập |
| SNAR (sonar) | `*.snar.jp` | Tự đăng nhập rồi vào thẳng マイページ. Chưa trơn tru hẳn. |
| Các site khác | mọi site `https://` | Adapter chung tự tìm ô ID và mật khẩu. Không tìm thấy thì bạn đăng nhập tay, các phần khác vẫn chạy. |

Adapter riêng cho MIWS, e2r, hệ マイナビ và hệ リクナビ: coming soon, khi có người gửi địa chỉ trang login. Danh sách ở [docs/ADAPTERS.md](docs/ADAPTERS.md).

## Đang phát triển

- **Làm ES bằng AI từ đầu tới cuối.** AI soạn, viết, sửa ES rồi điền vào form trên mypage. Kho ES hiện đã gợi ý sửa và soạn nháp được, phần còn lại đang làm.

## Cài đặt

Cần Windows 11, hoặc Windows 10 bản 1809 trở lên (64-bit, x64).

| | Tải về | Chạy từ mã nguồn |
|---|---|---|
| Dành cho | Người muốn dùng | Người muốn sửa |
| Cần có | Không cần gì thêm | [uv](https://docs.astral.sh/uv/) |
| Mở bằng | `shuukatsu.exe` | `shuukatsu.bat` |

### Tải về

1. Lấy file `win64.zip` ở [bản phát hành mới nhất](https://github.com/aizawalunaa/shuukAItsu/releases/latest).
2. Giải nén cả thư mục. `shuukatsu.exe` cần thư mục `_internal` nằm cạnh nó.
3. Chạy `shuukatsu.exe`.

App chưa ký số nên Windows SmartScreen có thể cảnh báo. Nếu file lấy đúng từ trang phát hành ở trên thì chọn **Thông tin thêm**, rồi **Vẫn chạy**.

### Chạy từ mã nguồn

1. Cài uv một lần: `winget install --id=astral-sh.uv -e`
2. Bấm **Code > Download ZIP** ở đầu trang này rồi giải nén, hoặc dùng `git clone`.
3. Bấm đúp `shuukatsu.bat`. Lần đầu uv tự tải Python 3.13 và thư viện nên mất vài phút.

Thích gõ lệnh thì:

```powershell
git clone https://github.com/aizawalunaa/shuukAItsu.git
cd shuukAItsu
uv sync
uv run shuukatsu
```

### Nhập từ Excel (không bắt buộc)

Tiện khi bạn đã có sẵn danh sách. Tạo file `.xlsx` hoặc `.xlsm`: dòng 1 của **sheet đầu tiên** là tiêu đề cột, mỗi dòng sau là một công ty.

| Tên công ty | URL mypage | Login ID | Mật khẩu |
|---|---|---|---|
| 株式会社サンプル | https://mypage.example.jp/login | dummy-id-01 | dummy-pass-01 |
| サンプル商事 | https://recruit.example.co.jp/ | dummy-id-02 | dummy-pass-02 |

- **Cột:** thứ tự tùy ý, có thêm cột khác cũng được. Chỉ tên công ty là bắt buộc. App nhận tiêu đề tiếng Việt, Anh, Nhật (`会社名`, `マイページURL`, `ログインID`, `パスワード`), và cho bạn xem lại các cột trước khi nhập.
- **ID, mật khẩu có số 0 ở đầu:** định dạng cột là **Text** trước khi gõ, nếu không Excel tự bỏ số 0.
- **Không dùng công thức:** app đọc chính công thức, không đọc kết quả.
- **Mỗi công ty một tên riêng:** tên đã có trong app thì app cập nhật công ty đó, ô trống giữ nguyên dữ liệu cũ.

Mật khẩu trong Excel thì ai mở file cũng đọc được. App chép mật khẩu vào Windows Credential Manager và không sửa file, nên **nhập xong hãy xóa cột mật khẩu hoặc xóa cả file**. Cũng có thể bỏ hẳn cột này rồi nhập mật khẩu trong app.

### Chọn AI (không bắt buộc)

Không có AI thì đăng nhập, lịch và Kho ES vẫn chạy. Bạn chỉ thiếu phần tóm tắt, hỏi đáp và giúp viết ES. Chọn trong Cài đặt:

| AI | Cần có |
|---|---|
| Gemini (mặc định) | Lệnh `agy`, đã đăng nhập |
| Claude | Lệnh `claude`, đã đăng nhập |
| ChatGPT | Lệnh `codex`, đã đăng nhập |
| API key | Key của OpenAI, Gemini, DeepSeek hoặc OpenRouter, hoặc địa chỉ tương thích OpenAI bất kỳ, kể cả Ollama và LM Studio trên máy bạn |

## Riêng tư và bảo mật

- **Mật khẩu** và API key chỉ nằm trong Windows Credential Manager. Không có trong cơ sở dữ liệu, log hay bản sao lưu.
- **Dữ liệu của bạn** nằm trong thư mục `.shuukatsu` của tài khoản Windows. Không có máy chủ, không cần tài khoản shuukAItsu.
- **AI nhận được gì:** chữ mà bạn nhờ đọc, gồm trang, thư, bài ES. Login ID, mật khẩu, mã trong link và thông tin Hồ sơ như tên, email, điện thoại, địa chỉ được che trước khi gửi. Tên công ty và phần chữ còn lại vẫn được gửi, và không bộ lọc nào hoàn hảo.
- **Chẩn đoán** mặc định tắt. Bật lên thì log vẫn nằm trên máy bạn. Báo lỗi chỉ được đăng khi bạn tự bấm gửi.

Ghi gì, không ghi gì, từng dòng một: [docs/PRIVACY.md](docs/PRIVACY.md#tiếng-việt). Tìm ra lỗ hổng? [SECURITY.md](SECURITY.md) chỉ cách báo kín.

## Đóng góp

Thêm một hệ thống mypage, sửa câu dịch cho xuôi, báo lỗi kèm các bước làm lại: đều quý. Đừng dán ID, thư hay dữ liệu công ty thật vào issue. Cách cài và luật của project ở [CONTRIBUTING.md](CONTRIBUTING.md) (tiếng Anh).

## Dùng những gì

[Python](https://www.python.org/) · [PySide6 và Qt WebEngine](https://doc.qt.io/qtforpython-6/) · [keyring](https://github.com/jaraco/keyring) · [openpyxl](https://openpyxl.readthedocs.io/) · [SQLite](https://www.sqlite.org/) · [uv](https://docs.astral.sh/uv/) · [PyInstaller](https://pyinstaller.org/)

## Giấy phép

[MIT](LICENSE). Bản tải về có kèm Qt và PySide6 (LGPL-3.0) cùng các thư viện khác theo giấy phép riêng của chúng.
