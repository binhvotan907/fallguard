import { CheckCircleFilled, KeyOutlined, LockOutlined, MailOutlined, PhoneOutlined, SafetyCertificateFilled, UserOutlined, VideoCameraOutlined } from '@ant-design/icons'
import { Alert, Button, Form, Input, Typography } from 'antd'
import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api, errorMessage } from '../api/client'
import type { User } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { LangSwitch } from '../components/LangSwitch'
import { t } from '../i18n'

interface Check { valid: boolean; code: string; expires_at: string; cameras: { name: string; location: string | null }[] }

/** Người nhà tự tạo tài khoản bằng mã mời (vai trò người nhà, được gán sẵn camera trong mã). */
export default function RegisterPage() {
  const [params] = useSearchParams()
  const { loginWithToken } = useAuth()
  const nav = useNavigate()
  const [form] = Form.useForm()
  const [check, setCheck] = useState<Check | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const verify = async (code: string) => {
    setErr(null)
    setCheck(null)
    if (!code.trim()) return
    try {
      setCheck((await api.get<Check>(`/api/invites/check/${encodeURIComponent(code.trim())}`)).data)
    } catch (e) {
      setErr(errorMessage(e))
    }
  }
  useEffect(() => {
    const c = params.get('code')
    if (c) { form.setFieldValue('code', c.toUpperCase()); void verify(c) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const onFinish = async (v: { code: string; full_name: string; email: string; phone?: string; password: string }) => {
    setBusy(true)
    setErr(null)
    try {
      const { data } = await api.post<{ access_token: string; user: User }>('/api/auth/register', {
        code: v.code, full_name: v.full_name, email: v.email, phone: v.phone || null, password: v.password,
      })
      loginWithToken(data.access_token, data.user)
      nav('/', { replace: true })
    } catch (e) {
      setErr(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="login-wrap" style={{ gridTemplateColumns: '1fr' }}>
      <div className="login-form" style={{ maxWidth: 520, margin: '0 auto', width: '100%' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <div className="logo"><SafetyCertificateFilled style={{ fontSize: 16 }} /></div>
          <span style={{ fontWeight: 680, fontSize: 16 }}>FallGuard</span>
          <div style={{ marginLeft: 'auto' }}><LangSwitch bordered /></div>
        </div>
        <div className="login-card">
          <h2>{t('Tạo tài khoản người nhà')}</h2>
          <Typography.Paragraph type="secondary" style={{ marginBottom: 20 }}>
            {t('Nhập mã mời do người lắp đặt camera hoặc người nhà gửi cho bạn. Sau khi tạo tài khoản, bạn sẽ thấy camera và nhận cảnh báo té ngã ngay lập tức.')}
          </Typography.Paragraph>
          {err && <Alert type="error" showIcon message={err} style={{ marginBottom: 16 }} />}
          <Form form={form} layout="vertical" requiredMark={false} onFinish={onFinish}>
            <Form.Item name="code" label={t('Mã mời')} rules={[{ required: true, message: t('Nhập mã mời') }]}>
              <Input size="large" prefix={<KeyOutlined />} placeholder="ABCD-2345" onBlur={(e) => void verify(e.target.value)}
                onChange={(e) => form.setFieldValue('code', e.target.value.toUpperCase())} style={{ letterSpacing: 2, fontWeight: 600 }} />
            </Form.Item>
            {check && (
              <Alert type="success" showIcon icon={<CheckCircleFilled />} style={{ marginBottom: 16 }}
                message={t('Mã hợp lệ - bạn được mời theo dõi:')}
                description={check.cameras.map((c) => <div key={c.name}><VideoCameraOutlined /> <b>{c.name}</b>{c.location ? ` - ${c.location}` : ''}</div>)} />
            )}
            <Form.Item name="full_name" label={t('Họ tên')} rules={[{ required: true, min: 2, message: t('Nhập họ tên') }]}>
              <Input size="large" prefix={<UserOutlined />} autoComplete="name" />
            </Form.Item>
            <Form.Item name="email" label="Email" rules={[{ required: true, type: 'email', message: t('Nhập email hợp lệ') }]}>
              <Input size="large" prefix={<MailOutlined />} autoComplete="email" />
            </Form.Item>
            <Form.Item name="phone" label={t('Điện thoại (không bắt buộc)')}>
              <Input size="large" prefix={<PhoneOutlined />} inputMode="tel" autoComplete="tel" />
            </Form.Item>
            <Form.Item name="password" label={t('Mật khẩu')} rules={[{ required: true, min: 6, message: t('Mật khẩu tối thiểu 6 ký tự') }]}>
              <Input.Password size="large" prefix={<LockOutlined />} autoComplete="new-password" />
            </Form.Item>
            <Form.Item name="confirm" label={t('Nhập lại mật khẩu')} dependencies={['password']}
              rules={[{ required: true, message: t('Nhập lại mật khẩu') }, ({ getFieldValue }) => ({
                validator: (_, v) => (!v || v === getFieldValue('password') ? Promise.resolve() : Promise.reject(new Error(t('Mật khẩu nhập lại không khớp')))),
              })]}>
              <Input.Password size="large" prefix={<LockOutlined />} autoComplete="new-password" />
            </Form.Item>
            <Button type="primary" htmlType="submit" block size="large" loading={busy}>{t('Tạo tài khoản')}</Button>
          </Form>
          <Typography.Paragraph type="secondary" style={{ marginTop: 16, fontSize: 13 }}>
            {t('Đã có tài khoản?')} <Link to="/login">{t('Đăng nhập')}</Link> {t('rồi nhập mã ở trang chủ để thêm camera.')}
          </Typography.Paragraph>
        </div>
      </div>
    </div>
  )
}
