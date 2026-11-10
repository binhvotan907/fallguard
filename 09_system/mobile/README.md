# FallGuard mobile (iPhone / Android)

App Expo (React Native, SDK 58, Expo Router). Chức năng: đăng nhập (kiểm tra kết nối máy chủ), tổng quan (biểu đồ 7 ngày), danh sách
cảnh báo realtime, màn hình báo động toàn màn hình (rung + thông báo) khi có té ngã, chi tiết cảnh báo (tiến trình xử lý, nhận xử lý,
hoàn tất kèm ghi chú, đánh giá, diễn biến), xem camera trực tiếp, cài đặt.

- **Ngôn ngữ:** Tiếng Việt / English (Cài đặt → Ngôn ngữ, hoặc nút ở màn đăng nhập). Bản dịch trong `src/lib/en.ts`
  (khóa là câu tiếng Việt; câu thiếu bản dịch hiện tiếng Việt).
- **Giao diện:** Hệ thống / Sáng / Tối (Cài đặt → Giao diện).
- Khung tải dữ liệu, trạng thái lỗi có nút thử lại, thanh báo mất kết nối realtime, thông báo nhỏ sau mỗi thao tác, rung phản hồi.

## Chạy thử trên iPhone (Expo Go)

1. iPhone và máy chạy FallGuard dùng chung wifi. Cài **Expo Go** từ App Store.
2. API phải nghe trên mọi địa chỉ mạng: `uvicorn app.main:app --host 0.0.0.0` (trong `09_system/backend`).
3. Chạy app:
   ```
   cd 09_system/mobile
   npm install --legacy-peer-deps
   npx expo start
   ```
   Quét mã QR bằng app Camera của iPhone → mở bằng Expo Go. Nếu không kết nối được: `npx expo start --tunnel`.
4. Đăng nhập: ô **Máy chủ** nhập IP của máy chạy API, ví dụ `192.168.1.110` (app tự thêm cổng 8000).

Windows hỏi cho phép Python / Node.js qua tường lửa thì chọn **Private networks** → Allow.

## Thông báo

- Khi app đang mở hoặc vừa chuyển nền: nhận sự kiện qua WebSocket → màn hình báo động đỏ, rung liên tục, thông báo cục bộ.
- Thông báo đẩy khi đã tắt app (Expo Push): cần Expo project id (`npx eas-cli init`), backend đã hỗ trợ gửi (`services/notifier.py`).

## Xem trước trên máy tính

`npx expo export --platform web` rồi mở `dist/index.html` qua một server tĩnh (cần `FG_CORS_ORIGINS` của API chứa địa chỉ đó).
Màn hình camera trực tiếp chỉ chạy trên điện thoại.

## Kiểm tra

```
npx tsc --noEmit
npx expo-doctor
```
