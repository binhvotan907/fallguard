import { Alert, Button, Card, Col, Form, Input, Row, Segmented, Switch, Tag, Typography } from 'antd'
import { MoonOutlined, SunOutlined } from '@ant-design/icons'
import { useState } from 'react'
import { api } from '../api/client'
import { useAction } from '../api/hooks'
import { useAuth } from '../auth/AuthContext'
import { PageHeader } from '../components/common'
import { useRealtime } from '../realtime/RealtimeProvider'
import { ROLE } from '../utils/format'
import { t, useI18n, type Lang } from '../i18n'
import { useThemeMode } from '../theme'

export default function SettingsPage() {
  const { user, refresh } = useAuth()
  const { muted, setMuted } = useRealtime()
  const { lang, setLang } = useI18n()
  const { mode, toggle } = useThemeMode()
  const [pwForm] = Form.useForm()
  const [perm, setPerm] = useState(typeof Notification !== 'undefined' ? Notification.permission : 'denied')
  const saveProfile = useAction((v: object) => api.patch('/api/auth/me', v), { success: t('Đã lưu thông tin'), onSuccess: () => void refresh() })
  const changePw = useAction((v: { current_password: string; new_password: string }) => api.post('/api/auth/change-password', v), {
    success: t('Đã đổi mật khẩu'), onSuccess: () => pwForm.resetFields(),
  })
  if (!user) return null

  return (
    <>
      <PageHeader eyebrow={t('Cá nhân')} title={t('Tài khoản')} subtitle={<>{user.email} - <Tag color={ROLE[user.role].color}>{ROLE[user.role].label}</Tag></>} />
      <Row gutter={[16, 16]}>
        <Col xs={24} lg={12}>
          <Card title={t('Thông tin cá nhân')}>
            <Form layout="vertical" initialValues={{ full_name: user.full_name, phone: user.phone }} onFinish={(v) => saveProfile.mutate(v)}>
              <Form.Item name="full_name" label={t('Họ tên')} rules={[{ required: true, message: t('Nhập họ tên') }]}><Input /></Form.Item>
              <Form.Item name="phone" label={t('Số điện thoại')}><Input /></Form.Item>
              <Button type="primary" htmlType="submit" loading={saveProfile.isPending}>{t('Lưu')}</Button>
            </Form>
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card title={t('Thông báo')}>
            <Row justify="space-between" style={{ marginBottom: 16 }}>
              <div><b>{t('Thông báo đẩy trên điện thoại')}</b><br /><Typography.Text type="secondary">{t('Nhận cảnh báo té ngã qua ứng dụng FallGuard')}</Typography.Text></div>
              <Switch checked={user.notify_push} onChange={(v) => saveProfile.mutate({ notify_push: v })} />
            </Row>
            <Row justify="space-between" style={{ marginBottom: 16 }}>
              <div><b>{t('Báo cả khi “nghi ngã”')}</b><br /><Typography.Text type="secondary">{t('Nhận thông báo sớm hơn 1,5 s nhưng có thể là báo nhầm')}</Typography.Text></div>
              <Switch checked={user.notify_suspected} onChange={(v) => saveProfile.mutate({ notify_suspected: v })} />
            </Row>
            <Row justify="space-between" style={{ marginBottom: 16 }}>
              <div><b>{t('Chuông báo động trên trình duyệt')}</b><br /><Typography.Text type="secondary">{t('Phát âm thanh khi có té ngã chưa ai nhận xử lý')}</Typography.Text></div>
              <Switch checked={!muted} onChange={(v) => setMuted(!v)} />
            </Row>
            {perm !== 'granted' ? (
              <Alert type="warning" showIcon message={t('Trình duyệt chưa cho phép hiện thông báo')}
                action={<Button size="small" onClick={() => void Notification.requestPermission().then(setPerm)}>{t('Cho phép')}</Button>} />
            ) : <Alert type="success" showIcon message={t('Trình duyệt sẽ hiện thông báo khi tab đang ẩn')} />}
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card title={t('Giao diện')}>
            <Row justify="space-between" align="middle" style={{ marginBottom: 16, gap: 12 }}>
              <div><b>{t('Ngôn ngữ')}</b><br /><Typography.Text type="secondary">{t('Ngôn ngữ hiển thị của giao diện')}</Typography.Text></div>
              <Segmented value={lang} onChange={(v) => setLang(v as Lang)} options={[{ label: 'Tiếng Việt', value: 'vi' }, { label: 'English', value: 'en' }]} />
            </Row>
            <Row justify="space-between" align="middle" style={{ gap: 12 }}>
              <div><b>{t('Chế độ hiển thị')}</b><br /><Typography.Text type="secondary">{t('Giao diện sáng hoặc tối')}</Typography.Text></div>
              <Segmented value={mode} onChange={(v) => { if (v !== mode) toggle() }}
                options={[{ label: t('Sáng'), value: 'light', icon: <SunOutlined /> }, { label: t('Tối'), value: 'dark', icon: <MoonOutlined /> }]} />
            </Row>
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card title={t('Đổi mật khẩu')}>
            <Form form={pwForm} layout="vertical" onFinish={(v) => changePw.mutate(v)}>
              <Form.Item name="current_password" label={t('Mật khẩu hiện tại')} rules={[{ required: true, message: t('Nhập mật khẩu') }]}><Input.Password autoComplete="current-password" /></Form.Item>
              <Form.Item name="new_password" label={t('Mật khẩu mới')} rules={[{ required: true }, { min: 6, message: t('Tối thiểu 6 ký tự') }]}><Input.Password autoComplete="new-password" /></Form.Item>
              <Form.Item name="confirm" label={t('Nhập lại mật khẩu mới')} dependencies={['new_password']}
                rules={[{ required: true }, ({ getFieldValue }) => ({ validator: (_, v) => (v === getFieldValue('new_password') ? Promise.resolve() : Promise.reject(new Error(t('Mật khẩu không khớp')))) })]}>
                <Input.Password autoComplete="new-password" />
              </Form.Item>
              <Button type="primary" htmlType="submit" loading={changePw.isPending}>{t('Đổi mật khẩu')}</Button>
            </Form>
          </Card>
        </Col>
      </Row>
    </>
  )
}
