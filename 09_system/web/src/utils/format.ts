import dayjs from 'dayjs'
import relativeTime from 'dayjs/plugin/relativeTime'
import type { AlertStatus, Role, Verdict } from '../api/types'
import { getLang, t } from '../i18n'

dayjs.extend(relativeTime)

/** Bảng nhãn đọc qua t() lúc truy cập → tự đổi theo ngôn ngữ. */
function tx<T extends object>(o: T): T {
  return new Proxy(o, {
    get(target, p) {
      const v = (target as Record<string | symbol, unknown>)[p]
      if (typeof v === 'string') return t(v)
      if (v && typeof v === 'object') return tx(v as object)
      return v
    },
  })
}
const numLocale = () => (getLang() === 'en' ? 'en-US' : 'vi-VN')

export const fmtTime = (s?: string | null) => (s ? dayjs(s).format('HH:mm:ss DD/MM/YYYY') : '-')
export const fmtShort = (s?: string | null) => (s ? dayjs(s).format('HH:mm DD/MM') : '-')
export const fromNow = (s?: string | null) => (s ? dayjs(s).fromNow() : '-')
export const pct = (v?: number | null, d = 1) => (v == null ? '-' : `${(v * 100).toFixed(d)}%`)

/** Dạng ngắn cho thẻ KPI: 45 giây - 20 phút - 2,5 giờ */
export function durationShort(sec?: number | null): string {
  if (sec == null) return '-'
  if (sec < 60) return t('{n} giây', { n: Math.round(sec) })
  if (sec < 3600) return t('{n} phút', { n: Math.round(sec / 60) })
  return t('{n} giờ', { n: (sec / 3600).toLocaleString(numLocale(), { maximumFractionDigits: 1 }) })
}

export function duration(sec?: number | null): string {
  if (sec == null) return '-'
  if (sec < 60) return t('{n} giây', { n: Math.round(sec) })
  if (sec < 3600) return t('{m} phút {s} giây', { m: Math.floor(sec / 60), s: Math.round(sec % 60) })
  return t('{h} giờ {m} phút', { h: Math.floor(sec / 3600), m: Math.round((sec % 3600) / 60) })
}

export const STATUS: Record<AlertStatus, { label: string; color: string; badge: 'error' | 'warning' | 'processing' | 'success' | 'default' }> = tx({
  suspected: { label: 'Nghi ngã', color: 'orange', badge: 'warning' },
  cancelled: { label: 'Đã hủy', color: 'default', badge: 'default' },
  confirmed: { label: 'Té ngã - chưa xử lý', color: 'red', badge: 'error' },
  acknowledged: { label: 'Đang xử lý', color: 'blue', badge: 'processing' },
  resolved: { label: 'Đã xử lý', color: 'green', badge: 'success' },
})

export const VERDICT: Record<Verdict, { label: string; color: string }> = tx({
  true_fall: { label: 'Té ngã thật', color: 'volcano' },
  false_alarm: { label: 'Báo nhầm', color: 'gold' },
})

export const RESOLUTION: Record<string, string> = tx({
  stood_up: 'Tự đứng dậy',
  manual: 'Người chăm sóc xử lý',
  missed: 'Báo bỏ sót',
})

export const ROLE: Record<Role, { label: string; color: string; desc: string }> = tx({
  admin: { label: 'Quản trị viên', color: 'magenta', desc: 'Toàn quyền: camera, người dùng, mô hình' },
  operator: { label: 'Nhân viên giám sát', color: 'geekblue', desc: 'Xem mọi camera, xử lý cảnh báo, giám sát mô hình' },
  viewer: { label: 'Người nhà / chăm sóc', color: 'cyan', desc: 'Chỉ xem và xử lý camera được gán' },
})

export const EVENT_KIND: Record<string, string> = tx({
  suspected: 'Nghi ngã',
  confirmed: 'Xác nhận té ngã',
  cancelled: 'Hủy cảnh báo',
  notified: 'Đã gửi thông báo',
  notify_failed: 'Gửi thông báo lỗi',
  acknowledged: 'Nhận xử lý',
  resolved: 'Hoàn tất',
  verdict: 'Đánh giá',
  missed: 'Báo bỏ sót',
  note: 'Ghi chú',
})

export const AUDIT_ACTION: Record<string, string> = tx({
  'auth.login': 'Đăng nhập',
  'auth.change_password': 'Đổi mật khẩu',
  'user.create': 'Tạo người dùng',
  'user.update': 'Sửa người dùng',
  'user.delete': 'Xóa người dùng',
  'camera.create': 'Thêm camera',
  'camera.update': 'Sửa camera',
  'camera.delete': 'Xóa camera',
  'model.promote': 'Triển khai mô hình',
  'model.rollback': 'Quay lại mô hình cũ',
  'alert.verdict': 'Đánh giá cảnh báo',
  'alert.missed': 'Báo bỏ sót',
  'model.promote_retrain': 'Triển khai mô hình tái huấn luyện',
  'model.promote_retrain_forced': 'Triển khai mô hình (bỏ qua cổng)',
  'model.mlflow_sync': 'Triển khai theo MLflow',
  'retrain.start': 'Bắt đầu tái huấn luyện',
  'retrain.auto': 'Tự động tái huấn luyện',
  'video_test.upload': 'Tải video kiểm thử',
  'video_test.delete': 'Xóa video kiểm thử',
  'auth.register': 'Tạo tài khoản bằng mã mời',
  'invite.create': 'Tạo mã mời',
  'invite.revoke': 'Thu hồi mã mời',
  'invite.redeem': 'Dùng mã mời',
  'camera.profile': 'Sửa hồ sơ người được chăm sóc',
})

export const METRIC_LABEL: Record<string, string> = tx({
  val_pr_auc: 'PR-AUC (VAL, MCFD)',
  ext_fall_recall: 'Test ngoài: tỉ lệ phát hiện ngã',
  ext_adl_alarm_rate: 'Test ngoài: tỉ lệ báo nhầm',
  ext_fall_recall_confirm_k: 'Phát hiện ngã (xác nhận 1,5 s)',
  ext_adl_alarm_rate_confirm_k: 'Báo nhầm (xác nhận 1,5 s)',
  holdout_fall_recall: 'Tập giữ riêng: phát hiện ngã (1,5 s)',
  holdout_adl_alarm_rate: 'Tập giữ riêng: báo nhầm (1,5 s)',
})

/** Định dạng số theo ngôn ngữ đang chọn. */
export const fmtNum = (v: number, d = 0) => v.toLocaleString(numLocale(), { minimumFractionDigits: d, maximumFractionDigits: d })
