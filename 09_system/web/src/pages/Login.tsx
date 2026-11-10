import { AlertFilled, CheckCircleFilled, LockOutlined, MailOutlined, MoonOutlined, SafetyCertificateFilled, SunOutlined } from '@ant-design/icons'
import { Alert, Button, Form, Input, Typography } from 'antd'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { errorMessage } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { APP_VERSION } from '../layout/AppLayout'
import { motion } from 'motion/react'
import { FadeIn, Stagger, StaggerItem } from '../components/motion'
import { t } from '../i18n'
import { LangSwitch } from '../components/LangSwitch'
import { useThemeMode } from '../theme'

export default function LoginPage() {
  const { login } = useAuth()
  const { mode, toggle } = useThemeMode()
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const onFinish = async (v: { email: string; password: string }) => {
    setBusy(true)
    setErr(null)
    try {
      await login(v.email, v.password)
    } catch (e) {
      setErr(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="login-wrap">
      <div className="login-form">
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <div className="logo"><SafetyCertificateFilled style={{ fontSize: 16 }} /></div>
          <span style={{ fontWeight: 680, fontSize: 16, letterSpacing: -0.2 }}>FallGuard</span>
          <div style={{ marginLeft: 'auto', display: 'flex', gap: 6 }}>
            <LangSwitch bordered />
            <Button icon={mode === 'dark' ? <SunOutlined /> : <MoonOutlined />} onClick={toggle} aria-label={t('Giao diện tối')} />
          </div>
        </div>
        <motion.div className="login-card" initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, ease: [0.22, 0.8, 0.24, 1] }}>
          <h2>{t('Đăng nhập')}</h2>
          <Typography.Paragraph type="secondary" style={{ marginBottom: 24 }}>{t('Đăng nhập để giám sát camera và xử lý cảnh báo té ngã.')}</Typography.Paragraph>
          {err && <Alert type="error" showIcon message={err} style={{ marginBottom: 16 }} />}
          <Form layout="vertical" onFinish={onFinish} requiredMark={false}>
            <Form.Item name="email" label="Email" rules={[{ required: true, message: t('Nhập email') }]}>
              <Input size="large" prefix={<MailOutlined style={{ color: 'var(--faint)' }} />} placeholder={t('ten@congty.vn')} autoComplete="username" autoFocus />
            </Form.Item>
            <Form.Item name="password" label={t('Mật khẩu')} rules={[{ required: true, message: t('Nhập mật khẩu') }]}>
              <Input.Password size="large" prefix={<LockOutlined style={{ color: 'var(--faint)' }} />} placeholder={t('Mật khẩu')} autoComplete="current-password" />
            </Form.Item>
            <Button type="primary" htmlType="submit" block size="large" loading={busy} style={{ marginTop: 4 }}>{t('Đăng nhập')}</Button>
          </Form>
          <Typography.Paragraph type="secondary" style={{ marginTop: 20, fontSize: 12.5 }}>
            {t('Người nhà có mã mời?')} <Link to="/register">{t('Tạo tài khoản bằng mã mời')}</Link>. {t('Quên mật khẩu? Liên hệ quản trị viên hệ thống.')}
          </Typography.Paragraph>
        </motion.div>
        <div style={{ fontSize: 12, color: 'var(--faint)' }}>FallGuard v{APP_VERSION} {t('- Khóa luận tốt nghiệp - Trường Đại học Công nghiệp TP.HCM')}</div>
      </div>

      <div className="login-side">
        <div style={{ fontSize: 12.5, color: '#94a3b8', fontWeight: 600, letterSpacing: .4 }}>{t('HỆ THỐNG MLOPS PHÁT HIỆN TÉ NGÃ QUA CAMERA')}</div>
        <div>
          <FadeIn delay={0.1}><div className="login-quote">{t('Phát hiện té ngã trong vài giây,')} <span>{t('thông báo ngay')}</span> {t('tới người chăm sóc.')}</div></FadeIn>
          <Stagger className="login-stats">
            <StaggerItem><div className="v">{t('94,7%')}</div><div className="l">{t('cú ngã được phát hiện')}<br />{t('(test ngoài, 357 cú ngã)')}</div></StaggerItem>
            <StaggerItem><div className="v">{t('~2 giây')}</div><div className="l">{t('từ lúc ngã tới')}<br />{t('lúc cảnh báo')}</div></StaggerItem>
            <StaggerItem><div className="v">{t('0 ảnh')}</div><div className="l">{t('chế độ riêng tư chỉ')}<br />{t('lưu khung xương')}</div></StaggerItem>
          </Stagger>
          <FadeIn delay={0.35}><div className="preview-card">
            <div className="preview-head"><span className="dot ok live" /> {t('Tính năng chính')}</div>
            <div className="preview-row"><AlertFilled style={{ color: '#fb7185' }} /> {t('Cảnh báo realtime trên web và điện thoại, có chuông báo động')}</div>
            <div className="preview-row"><CheckCircleFilled style={{ color: '#34d399' }} /> {t('Xác nhận tư thế 1,5 s: báo nhầm giảm từ 52 xuống 27 / 424 video')}</div>
            <div className="preview-row"><CheckCircleFilled style={{ color: '#60a5fa' }} /> {t('Quản lý phiên bản mô hình, giám sát hiệu năng khi chạy thật')}</div>
          </div></FadeIn>
        </div>
        <div style={{ fontSize: 12, color: '#64748b' }}>{t('YOLO11-pose - XGBoost - xác nhận tư thế hai mức - FastAPI - React')}</div>
      </div>
    </div>
  )
}
