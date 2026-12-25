# Bảng adapter mypage

Một adapter chỉ mô tả trang login của một hệ thống trông như thế nào. Cách thêm ở [cuối trang](#thêm-một-hệ-thống).

Trạng thái: `dự kiến` → `test fixture` → `đã thử thật (ngày)`. Site đổi giao diện làm adapter hỏng thì ghi `hỏng (ngày)`.

| Hệ thống | Mẫu URL | Adapter | Fixture | Trạng thái |
|---|---|---|---|---|
| Adapter chung (tìm ô `type=password` và nhãn ログインID/パスワード) | mọi site không khớp dòng nào bên dưới | `GENERIC` | `basic`, `with_other_buttons`, `failed`, `captcha`, `one_time_code`, `password_change`, `home_after_login` | test fixture |
| AXOL | host `axol.jp`, path `/zw/s/<mã công ty>_<năm>/mypage/login` | `AXOL` | `axol` (theo HTML thật ngày 2026-12-23), `axol_failed` (câu báo lỗi là phỏng đoán) | đã thử thật (2026-12-24) |
| i-web | host `mypage.<số>.i-webs.jp` hoặc `<công ty>.i-web.jpn.com` | `IWEB` | `iweb` | đã thử thật (2026-12-24) |
| SNAR (sonar) | host `<công ty>.snar.jp`, path `/login.aspx` | `SNAR` | `snar` | đã thử thật (2026-12-24) |

Hệ thống để nhiều công ty chung một host thì khai thêm `shared` (host dùng chung) và `folder` (đoạn đường dẫn của công ty), để app không gửi mật khẩu
sang công ty khác.

Mẫu URL chỉ điền khi đã thấy URL thật, không điền theo trí nhớ. Bỏ query string và mã công ty.

i-web trả mã 403 cho `curl`, phải mở bằng trình duyệt. Chưa có adapter cho MIWS, e2r, マイナビ/リクナビ系; thêm khi có URL thật.

## Thêm một hệ thống

1. **Mẫu URL:** so với host và đường dẫn đã parse, đủ hẹp để không khớp hệ thống khác. Bỏ query string, vì có site gắn mã cá nhân ở đó.
2. **Fixture:** lưu bản rút gọn của trang login vào `tests/fixtures/login/<tên>.html`, chỉ giữ form, ô nhập, nhãn, nút. Giữ nguyên `id`,
   `name`, `type`, `class` của ô ID, ô mật khẩu và nút login. Thay tên công ty bằng `株式会社サンプル`, để trống `value` của hai ô đó, ô hidden thì
   ghi `dummy-...`. Gắn `data-test="login"` vào nút đăng nhập để test đối chiếu, adapter không được dùng thuộc tính này.
3. **Adapter:** thêm một mục `Adapter(...)` vào `ADAPTERS` trong `src/shuukatsu/adapters/__init__.py`. Mỗi selector khớp đúng một phần tử, và
   selector nút chỉ khớp nút đăng nhập. Ưu tiên `name`, `id`, tránh `nth-child`. Thêm tên vào enum `System` trong `diagnostics.py` và bảng
   trong [PRIVACY.md](PRIVACY.md).
4. **Test:** `uv run pytest`. `tests/test_login_fixtures.py` tự kiểm tra mọi fixture mới. Không đăng nhập site thật để thử.
