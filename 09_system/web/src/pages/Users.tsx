import { DeleteOutlined, EditOutlined, PlusOutlined, SearchOutlined } from '@ant-design/icons'
import { Badge, Button, Card, Col, Form, Input, Modal, Popconfirm, Radio, Row, Select, Space, Switch, Table, Tag, Typography } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { useState } from 'react'
import { api } from '../api/client'
import { useAction, useCameras, useUsers } from '../api/hooks'
import type { Role, User } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { PageHeader } from '../components/common'
import { fromNow, ROLE } from '../utils/format'
import { t } from '../i18n'

interface FormValues { email: string; full_name: string; phone?: string; password?: string; role: Role; is_active: boolean; camera_ids: number[] }

export default function UsersPage() {
  const { user: me } = useAuth()
  const [q, setQ] = useState('')
  const [page, setPage] = useState(1)
  const { data, isFetching } = useUsers(q, page)
  const { data: cams = [] } = useCameras()
  const [editing, setEditing] = useState<User | 'new' | null>(null)
  const [form] = Form.useForm<FormValues>()
  const role = Form.useWatch('role', form)
  const save = useAction(async (v: FormValues) => {
    const body = { ...v, password: v.password || undefined }
    if (editing === 'new') await api.post('/api/users', body)
    else await api.patch(`/api/users/${(editing as User).id}`, { ...body, email: undefined })
  }, { success: t('Đã lưu thành viên'), invalidate: [['users']], onSuccess: () => setEditing(null) })
  const del = useAction((id: number) => api.delete(`/api/users/${id}`), { success: t('Đã xóa người dùng'), invalidate: [['users']] })

  const open = (u: User | 'new') => {
    setEditing(u)
    form.resetFields()
    form.setFieldsValue(u === 'new' ? { role: 'viewer', is_active: true, camera_ids: [] } : { ...u, phone: u.phone ?? undefined, password: '' })
  }
  const camName = (id: number) => cams.find((c) => c.id === id)?.name ?? `#${id}`

  const columns: ColumnsType<User> = [
    { title: t('Người dùng'), key: 'u', render: (_, u) => <Space direction="vertical" size={0}><b>{u.full_name}</b><Typography.Text type="secondary" style={{ fontSize: 12 }}>{u.email}{u.phone ? ` - ${u.phone}` : ''}</Typography.Text></Space> },
    { title: t('Vai trò'), dataIndex: 'role', width: 120, render: (r: Role) => <Tag color={ROLE[r].color}>{ROLE[r].label}</Tag> },
    { title: t('Camera'), key: 'cams', responsive: ['md'], render: (_, u) => u.role === 'viewer' ? (u.camera_ids.length ? u.camera_ids.map((id) => <Tag key={id}>{camName(id)}</Tag>) : <Typography.Text type="secondary">{t('Chưa gán')}</Typography.Text>) : <Typography.Text type="secondary">{t('Tất cả')}</Typography.Text> },
    { title: t('Trạng thái'), dataIndex: 'is_active', width: 130, responsive: ['md'], render: (a: boolean) => <Badge status={a ? 'success' : 'default'} text={a ? t('Hoạt động') : t('Đã khóa')} /> },
    { title: t('Đăng nhập gần nhất'), dataIndex: 'last_login_at', width: 150, responsive: ['lg'], render: (v) => fromNow(v) },
    { title: '', key: 'act', width: 100, render: (_, u) => (
      <Space>
        <Button size="small" icon={<EditOutlined />} onClick={() => open(u)} />
        {u.id !== me?.id && (
          <Popconfirm title={t('Xóa {name}?', { name: u.full_name })} okText={t('Xóa')} okButtonProps={{ danger: true }} cancelText={t('Hủy')} onConfirm={() => del.mutate(u.id)}>
            <Button size="small" danger icon={<DeleteOutlined />} />
          </Popconfirm>
        )}
      </Space>) },
  ]

  return (
    <>
      <PageHeader eyebrow={t('Quản trị')} title={t('Thành viên gia đình')} subtitle={t('Tài khoản các thành viên và camera mỗi người được xem. Thành viên tự thêm camera của mình, hoặc quản trị viên gán camera ở đây.')}
        extra={<Button type="primary" icon={<PlusOutlined />} onClick={() => open('new')}>{t('Thêm thành viên')}</Button>} />
      <Card>
        <Input allowClear prefix={<SearchOutlined />} placeholder={t('Tìm theo tên, email, số điện thoại')} style={{ maxWidth: 360, marginBottom: 16 }}
          onChange={(e) => { setQ(e.target.value); setPage(1) }} />
        <Table rowKey="id" columns={columns} dataSource={data?.items} loading={isFetching && !data} tableLayout="fixed"
          pagination={{ current: page, pageSize: 20, total: data?.total, onChange: setPage }} />
      </Card>
      <Modal open={!!editing} title={editing === 'new' ? t('Thêm thành viên') : t('Sửa thành viên')} width={640} okText={t('Lưu')} cancelText={t('Hủy')}
        confirmLoading={save.isPending} onOk={() => form.submit()} onCancel={() => setEditing(null)} destroyOnHidden>
        <Form form={form} layout="vertical" onFinish={(v) => save.mutate(v)} requiredMark="optional">
          <Row gutter={16}>
            <Col xs={24} md={12}><Form.Item name="full_name" label={t('Họ tên')} rules={[{ required: true, message: t('Nhập họ tên') }]}><Input /></Form.Item></Col>
            <Col xs={24} md={12}><Form.Item name="phone" label={t('Số điện thoại')}><Input /></Form.Item></Col>
            <Col xs={24} md={12}><Form.Item name="email" label="Email" rules={[{ required: true, type: 'email', message: t('Email không hợp lệ') }]}><Input disabled={editing !== 'new'} /></Form.Item></Col>
            <Col xs={24} md={12}>
              <Form.Item name="password" label={editing === 'new' ? t('Mật khẩu') : t('Mật khẩu mới')} extra={editing === 'new' ? undefined : t('Để trống nếu không đổi')}
                rules={[{ required: editing === 'new', message: t('Nhập mật khẩu') }, { min: 6, message: t('Tối thiểu 6 ký tự') }]}>
                <Input.Password autoComplete="new-password" />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item name="role" label={t('Vai trò')}>
            <Radio.Group>
              <Space direction="vertical">
                {(Object.keys(ROLE) as Role[]).map((r) => (
                  <Radio key={r} value={r} disabled={editing !== 'new' && (editing as User | null)?.id === me?.id && r !== 'admin'}>
                    <b>{ROLE[r].label}</b> <Typography.Text type="secondary">- {ROLE[r].desc}</Typography.Text>
                  </Radio>
                ))}
              </Space>
            </Radio.Group>
          </Form.Item>
          {role === 'viewer' && (
            <Form.Item name="camera_ids" label={t('Camera được xem / nhận cảnh báo')}>
              <Select mode="multiple" options={cams.map((c) => ({ value: c.id, label: `${c.name}${c.location ? ' - ' + c.location : ''}` }))} placeholder={t('Chọn camera')} />
            </Form.Item>
          )}
          <Form.Item name="is_active" label={t('Cho phép đăng nhập')} valuePropName="checked"><Switch disabled={editing !== 'new' && (editing as User | null)?.id === me?.id} /></Form.Item>
        </Form>
      </Modal>
    </>
  )
}
