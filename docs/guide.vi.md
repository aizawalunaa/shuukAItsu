# Hướng dẫn dùng shuukAItsu

Từng nút, từng phím tắt. Giới thiệu và cách cài ở [README.vi.md](../README.vi.md), chuyển dữ liệu sang máy khác ở
[portable.md](portable.md), cài để sửa code ở [CONTRIBUTING.md](../CONTRIBUTING.md).

## Dùng app

Bản tải về thì bấm đúp `shuukatsu.exe`. Chạy từ mã nguồn thì bấm đúp `shuukatsu.bat` trong Explorer. Trong PowerShell phải gõ `.\shuukatsu.bat` (có `.\` ở đầu). Muốn mở giao diện cũ thì gõ `uv run shuukatsu --cu`. Muốn có shortcut thì bấm chuột phải vào file, chọn tạo lối tắt rồi kéo ra Desktop.

- **Dashboard:** nút trên cùng bên trái. Hiện hạn chót và sự kiện theo từng nhóm, trong mỗi nhóm việc gần nhất ở trên. Bấm vào một dòng để mở công ty đó, ✓ là đã xong, biểu tượng con mắt là ẩn đi. Sự kiện tự có sau mỗi lần Tóm tắt, hoặc bấm Thêm để ghi tay.
- **Biểu đồ các tuần tới:** ở đầu dashboard, mỗi việc là một vạch ở đúng ngày của nó. Vạch hồng, chân đặc là hạn chót. Rê chuột để xem chi tiết, bấm để mở công ty.
- **Thêm vào Google Calendar:** nút hình tờ lịch ở mỗi sự kiện sắp tới. Trình duyệt của máy mở ra với sự kiện đã điền sẵn, bạn kiểm tra rồi bấm Lưu. Cần đăng nhập Google sẵn trong trình duyệt đó.
- **Khối, nhóm, công ty:** trên đầu dashboard chọn Bunkei, Rikei hoặc Cả hai, và chọn những công ty muốn xem. App nhớ lựa chọn. Sự kiện chia thành Intern, Senko, Seminar, Khác. Việc không ghi rõ khối thì luôn hiện. Bấm hình cái nhãn trên từng dòng để đổi khối hoặc nhóm nếu AI xếp sai.
- **Cập nhật tất cả:** nút ở dashboard, đổi tên theo khối đang chọn (Cập nhật Bunkei, Cập nhật Rikei). Bản tóm tắt chỉ viết cho khối đó. App mở hai công ty cùng lúc (hai công ty cùng hệ thống mypage thì chờ nhau), đăng nhập, đọc trang đầu và các thư chưa đọc trong hộp thư (tối đa 10 thư mỗi công ty mỗi lần), rồi nhờ AI tóm tắt nếu có gì mới. Thư app mở sẽ thành đã đọc trên mypage, tên các thư đó nằm ở cuối bản tóm tắt. Công ty cần bạn tự xử lý được liệt kê bằng màu hồng. Không tìm thấy hộp thư hoặc đọc chưa hết thì dòng kết quả có ghi. App lưu khung của hai trang này vào `~/.shuukatsu/scan` (đã lọc ID, mật khẩu, còn tên bạn) để sửa khi đọc sai, không gửi đi đâu.
- **Có gì mới:** ô số màu hồng cạnh tên công ty là số dòng mới trên trang đầu. Mở công ty đó, các dòng mới hiện trong ngăn AI.
- **Công ty đang nhận gì:** cuối dashboard, dưới tên mỗi công ty là tình trạng AI đọc được cho khối đang chọn (vd Đang nhận entry) và việc sắp tới gần nhất.
- **Bước tuyển chọn:** nút nhỏ bên phải mỗi công ty ở cuối dashboard, là bước của bạn. App vào được mypage thì mặc định là プレエントリー. Có dấu hỏi là AI gợi ý, bấm vào để xác nhận hoặc sửa.
- **Xuất lịch:** biểu tượng lịch ở dashboard, lưu file `.ics` rồi nhập vào Google Calendar để điện thoại nhắc.
- **Kho ES:** lưu 志望動機, ガクチカ theo công ty, có đếm chữ và nút sao chép.
- **Mở công ty:** bấm vào tên ở danh sách. Thấy trang login thì app điền ID, mật khẩu và bấm đăng nhập.
- **Nút login kèm đồng ý điều khoản** (AXOL: 規約に同意してログイン): lần đầu app chỉ điền, bạn tự bấm. Những lần sau app tự bấm.
- **App dừng, bạn tự làm:** khi có CAPTCHA, mã xác minh, hoặc đăng nhập thất bại. Thất bại 2 lần thì app không tự thử nữa. Sửa mật khẩu, hoặc bấm biểu tượng chìa khóa > "Cho app thử đăng nhập lại".
- **Thêm URL còn thiếu:** chọn công ty, bấm Thêm URL.
- **Tóm tắt, hỏi AI:** ở cột bên phải. App lọc mật khẩu và login ID rồi mới gửi chữ trên trang cho AI. Tên và nội dung khác trên trang vẫn được gửi.
- **Sửa, xóa, yêu thích:** bấm chuột phải vào công ty.
- **Cỡ trang web:** trang quá rộng được tự thu nhỏ cho vừa. Muốn xem cỡ thật thì tắt biểu tượng khung chữ nhật cạnh thanh địa chỉ.
- **Rộng chỗ cho trang web:** bấm biểu tượng bong bóng chat ở góc phải trên khung web để ẩn hoặc hiện ngăn AI. Ngăn này chỉ có khi đang mở một công ty.
- **Lỡ tay đánh dấu xong hoặc ẩn sự kiện:** bấm Hoàn tác ở thông báo dưới cùng, hiện trong 6 giây.
- **Cài đặt:** nút dưới cùng bên trái. Chọn AI (Gemini qua `agy`, `claude -p`, ChatGPT qua `codex`, hoặc AI bất kỳ bằng API key), model, thời gian chờ, bấm Thử AI để xem có chạy không. Chọn ngôn ngữ Việt, Anh, Nhật (lần đầu mở app thì theo Windows). Chọn màu theo Windows, sáng hoặc tối. Sao lưu, khôi phục, xuất Kho ES ra file chữ. Giới hạn cache mỗi công ty, số ngày giữ khung trang, nút dọn cache. Mục Chẩn đoán: bật ghi log (mặc định tắt), xem, xóa log, báo lỗi trên GitHub.

- **App tắt đột ngột hoặc màn hình trắng:** lần mở sau app hỏi có mở ở chế độ an toàn (không dùng card đồ họa) không. Tự bật thì gõ `.\shuukatsu.bat --safe-mode`.
- **Máy mới, hoặc vừa lấy dữ liệu từ máy cũ:** trang đầu có ba bước: danh sách công ty, mật khẩu còn thiếu, thử AI.

| Phím | Việc |
|---|---|
| Ctrl+K | Tìm công ty, Enter để mở công ty khớp đầu tiên |
| Ctrl+1, Ctrl+2, Ctrl+, | Dashboard, Kho ES, Cài đặt |
| Ctrl+J | Ẩn hoặc hiện ngăn AI |
| Ctrl+F | Tìm chữ trong trang web đang mở |
| F5 hoặc Ctrl+R | Tải lại trang web |
| Alt+←, Alt+→ | Lùi, tiến |

Khi có lỗi, app hiện một dòng báo loại lỗi và vị trí trong code. Đã bật chẩn đoán thì có thêm nút Báo lỗi: app soạn sẵn
nội dung, bạn xem, sửa, rồi tự gửi lên GitHub Issue (công khai). App không tự gửi gì. Ghi gì, không ghi gì, cách xóa:
[PRIVACY.md](PRIVACY.md) (Tiếng Việt, English, 日本語).

## Dữ liệu cá nhân nằm ở đâu

- Mật khẩu: chỉ trong Windows Credential Manager. Không có trong file nào của project.
- Cookie, phiên đăng nhập, cơ sở dữ liệu: trong `C:\Users\<tên>\.shuukatsu`, ngoài thư mục code. Bản cũ để trong `data/`, app tự chuyển ở lần mở đầu tiên.
- Log chẩn đoán: `.shuukatsu\logs`, chỉ khi bạn đã bật. Không có dữ liệu cá nhân, xem [PRIVACY.md](PRIVACY.md).
- Bản sao lưu: `.shuukatsu\backups`, mỗi ngày mở app một bản, giữ 14 bản. Cùng ổ đĩa với bản chính, nên thỉnh thoảng dùng Sao lưu ra file để cất chỗ khác.
- File Excel danh sách tài khoản: git bỏ qua. Sau khi import xong nên xóa cột mật khẩu.

Hook pre-commit chặn commit nếu có file Excel/CSV, thư mục `data/`, `.env`, log, cơ sở dữ liệu, hoặc chuỗi giống mật khẩu/token. Nếu test cần một giá trị giả, đặt chữ `dummy` trong giá trị đó.
