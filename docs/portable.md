# Chuyển app sang máy khác

Không cần cài Python, uv hay Git trên máy mới. Không cần quyền admin.

## Danh sách kiểm tra

### Ở máy cũ

- [ ] Có file `shuukatsu-<phiên bản>-win64.zip`, tải ở [trang Releases](https://github.com/aizawalunaa/shuukAItsu/releases) hoặc tự làm theo mục [Đóng gói](#đóng-gói).
- [ ] Trong app: **Cài đặt > Sao lưu ra file**, được một file `.db`. Trong đó có tên công ty, URL, login ID, bản tóm tắt,
  sự kiện, Kho ES, Hồ sơ. **Không có mật khẩu và cookie.** Vẫn là dữ liệu cá nhân, nên chép bằng USB hoặc ổ mạng riêng.
- [ ] Có sẵn mật khẩu để nhập lại (trình quản lý mật khẩu, hoặc file Excel). App không xuất mật khẩu ra được.

### Ở máy mới

- [ ] Windows 10 bản 1809 trở lên hoặc Windows 11, loại 64-bit thường (x64).
- [ ] Giải nén file zip vào một thư mục của bạn, vd `C:\Users\<tên>\shuukatsu`. Giải nén **cả thư mục**, không chạy thẳng trong
  file zip và không tách riêng `shuukatsu.exe` khỏi thư mục `_internal`.
- [ ] Bấm đúp `shuukatsu.exe`. App chưa có chữ ký số, nên Windows có thể hiện "Windows đã bảo vệ PC của bạn". Bấm **Thông tin
  thêm > Vẫn chạy** nếu file zip lấy từ trang phát hành của project, hoặc do bạn tự đóng gói.
- [ ] Bước 1 trên trang đầu: **Lấy từ máy cũ**, chọn file `.db`.
- [ ] Bước 2: bấm tên từng công ty còn thiếu, nhập mật khẩu. Mật khẩu được cất vào Windows Credential Manager của máy này.
- [ ] Bước 3: muốn dùng AI thì cài `agy`, `claude` hoặc `codex` trên máy này và đăng nhập (dùng API key thì nhập lại key, vì key không nằm trong file sao lưu), rồi bấm **Thử AI**. Không cài thì phần còn
  lại của app vẫn chạy.
- [ ] Mở thử một công ty. Lần đầu phải đăng nhập lại vì cookie không đi theo, site có thể hỏi mã xác minh.
- [ ] Bấm **Xong, ẩn phần này**.

## Những điều cần biết

- **Máy mới đã có dữ liệu khác:** Lấy từ máy cũ sẽ **thay** dữ liệu đang có, không gộp. App tự sao lưu bản đang có trước khi thay.
- **Không ghép nhầm mật khẩu:** công ty nào không chắc là cùng một tài khoản thì nhận số thứ tự mới và phải nhập lại mật khẩu. Chép tay cả thư mục `~/.shuukatsu` sang cũng được kiểm tra như vậy lúc mở app, nhưng nên dùng file sao lưu.
- **Dữ liệu nằm ở** `C:\Users\<tên>\.shuukatsu`, không nằm trong thư mục app. Lên bản mới thì xóa thư mục app cũ, giải nén bản mới.
- **App tắt đột ngột hoặc màn hình trắng:** mở PowerShell trong thư mục app rồi gõ `.\shuukatsu.exe --safe-mode`.
- **Gửi lỗi:** Cài đặt > Chẩn đoán: bật ghi log, làm lại việc bị lỗi, rồi bấm Báo lỗi trên GitHub. App cho xem trước, bạn tự
  gửi. Log có gì: [PRIVACY.md](PRIVACY.md).
- **Gỡ app:** xóa thư mục app và `~/.shuukatsu`. Mật khẩu xóa trong Credential Manager của Windows, các mục tên `shuukatsu-mypage`.

## Đóng gói

```powershell
uv run --group build python scripts/build.py
```

Script đóng gói, bỏ phần Qt không dùng, kiểm tra không có file dữ liệu và đường dẫn của máy này lọt vào, rồi nén thành zip.

```powershell
uv run python scripts/try_build.py dist/thu
```

Lệnh này thử file zip với thư mục người dùng trống và `PATH` không có Python: màn hình lần đầu, đọc Credential Manager, mở một
mypage mẫu, chế độ an toàn. Ảnh chụp nằm ở `dist/thu`.

### Vì sao PyInstaller, không phải Nuitka

- PyInstaller có sẵn phần xử lý QtWebEngine (tiến trình `QtWebEngineProcess.exe`, file `.pak`, ICU) và `keyring`. Đây là hai chỗ
  dễ hỏng nhất.
- Nuitka phải dịch sang C, nên cần thêm trình biên dịch và build lâu hơn nhiều. Phần nặng của app là Chromium, dịch code Python
  không làm nó nhanh hơn.
- Chọn dạng **thư mục** chứ không phải một file exe: dạng một file phải giải nén mấy trăm MB ra thư mục tạm mỗi lần mở.
