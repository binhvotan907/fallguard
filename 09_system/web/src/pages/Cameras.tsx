import { DeleteOutlined, EditOutlined, PlusOutlined, UserAddOutlined } from '@ant-design/icons'
import { Alert, Button, Card, Col, Form, Input, InputNumber, Modal, Popconfirm, Radio, Row, Space, Switch, Table, Tag, Tooltip, Typography } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { useState } from 'react'
import { api } from '../api/client'
import { useAction, useCameras } from '../api/hooks'
import type { Camera } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { CameraStatus, PageHeader } from '../components/common'
import { InviteModal } from '../components/InviteModal'
import { fromNow } from '../utils/format'
import { t, tMsg } from '../i18n'

type FormValues = Omit<Camera, 'id' | 'status' | 'status_message' | 'last_heartbeat_at' | 'fps' | 'model_version' | 'created_at' | 'open_alerts' | 'viewers' | 'created_by_id' | 'can_manage'>

// ngưỡng và cách xác nhận của mô hình là cấu hình kỹ thuật → chỉ quản trị viên chỉnh
const TECH = ['threshold', 'confirm_seconds', 'confirm_rule'] as const

export default function CamerasPage() {
  const { can } = useAuth()
  const admin = can('admin')
  const { data: cams = [], isLoading } = useCameras()
  const [editing, setEditing] = useState<Camera | 'new' | null>(null)
  const [inviteFor, setInviteFor] = useState<Camera | null>(null)
  const [form] = Form.useForm<FormValues>()
  const inv = { invalidate: [['cameras'], ['overview']] }
  const save = useAction((form: FormValues) => {
    const v: Partial<FormValues> = { ...form }
    if (!admin) TECH.forEach((k) => delete v[k])
    return editing === 'new' ? api.post('/api/cameras', v) : api.patch(`/api/cameras/${(editing as Camera).id}`, v)
  },
    { success: t('Đã lưu camera - worker sẽ tự áp dụng cấu hình mới'), ...inv, onSuccess: () => setEditing(null) })
  const del = useAction((id: number) => api.delete(`/api/cameras/${id}`), { success: t('Đã xóa camera'), ...inv })
  const toggle = useAction((c: Camera) => api.patch(`/api/cameras/${c.id}`, { enabled: !c.enabled }), inv)

  const open = (c: Camera | 'new') => {
    setEditing(c)
    form.resetFields()
    form.setFieldsValue(c === 'new'
      ? { enabled: true, privacy_mode: true, confirm_seconds: 1.5, confirm_rule: 'k', threshold: null } as Partial<FormValues>
      : { ...c, source_url: c.source_url ?? '' })
  }

  const actions = (c: Camera) => (
        <Space>
          <Tooltip title={t('Mời người nhà theo dõi')}><Button size="small" icon={<UserAddOutlined />} onClick={() => setInviteFor(c)} /></Tooltip>
          {c.can_manage ? <>
            <Tooltip title={c.enabled ? t('Tắt camera') : t('Bật camera')}><Switch size="small" checked={c.enabled} onChange={() => toggle.mutate(c)} /></Tooltip>
            <Button size="small" icon={<EditOutlined />} onClick={() => open(c)} />
            <Popconfirm title={t('Xóa camera này?')} description={t('Toàn bộ lịch sử cảnh báo của camera cũng bị xóa.')} okText={t('Xóa')} okButtonProps={{ danger: true }} cancelText={t('Hủy')} onConfirm={() => del.mutate(c.id)}>
              <Button size="small" danger icon={<DeleteOutlined />} />
            </Popconfirm>
          </> : <Tag>{t('Được chia sẻ')}</Tag>}
        </Space>
  )
  const status = (c: Camera) => (
    <Space direction="vertical" size={0}><CameraStatus cam={c} />{admin && c.status_message && c.status !== 'online' && <Typography.Text type="secondary" style={{ fontSize: 12 }}>{tMsg(c.status_message)}</Typography.Text>}<Typography.Text type="secondary" style={{ fontSize: 12 }}>{admin ? t('Heartbeat {v}', { v: fromNow(c.last_heartbeat_at) }) : t('Cập nhật {v}', { v: fromNow(c.last_heartbeat_at) })}</Typography.Text></Space>
  )

  const columns: ColumnsType<Camera> = [
    // điện thoại (< 576 px): một cột gộp tên, trạng thái, nút thao tác; các cột còn lại chỉ hiện từ màn hình sm trở lên
    { title: t('Camera|cột'), key: 'm', responsive: ['xs'], render: (_, c) => (
      <div className="m-cell">
        <div><b>{c.name}</b><div className="cell-sub">{c.location ?? '-'}</div></div>
        {status(c)}
        {actions(c)}
      </div>) },
    { title: t('Camera|cột'), key: 'name', responsive: ['sm'], render: (_, c) => <Space direction="vertical" size={0}><b>{c.name}</b><Typography.Text type="secondary" style={{ fontSize: 12 }}>{c.location ?? '-'}</Typography.Text>
      {!admin && c.privacy_mode && <Tag color="purple" style={{ marginTop: 4 }}>{t('Riêng tư')}</Tag>}</Space> },
    { title: t('Trạng thái'), key: 'st', responsive: ['sm'], render: (_, c) => status(c) },
    // cấu hình mô hình và phiên bản mô hình chỉ có ý nghĩa với quản trị viên
    ...(!admin ? [] : [{ title: t('Cấu hình'), key: 'cfg', responsive: ['md' as const], render: (_: unknown, c: Camera) => (
      <Space wrap size={4}>
        <Tag>{c.threshold ? t('Ngưỡng {v}', { v: c.threshold }) : t('Ngưỡng của mô hình')}</Tag>
        <Tag>{c.confirm_seconds > 0 ? t('Xác nhận {s} s - quy tắc {r}', { s: c.confirm_seconds, r: c.confirm_rule.toUpperCase() }) : t('Báo ngay')}</Tag>
        {c.privacy_mode && <Tag color="purple">{t('Riêng tư')}</Tag>}
      </Space>) },
    { title: t('Mô hình'), dataIndex: 'model_version', responsive: ['xl' as const], ellipsis: true, render: (v: string | null) => <span className="mono">{v ?? '-'}</span> }]),
    { title: '', key: 'act', width: 220, responsive: ['sm'], render: (_: unknown, c: Camera) => actions(c) },
  ]

  return (
    <>
      <PageHeader eyebrow={admin ? t('Thiết bị') : t('Gia đình')} title={admin ? t('Camera') : t('Camera của tôi')}
        subtitle={admin ? t('Tất cả camera trong gia đình và cấu hình phát hiện từng camera')
          : t('Camera bạn tự thêm (sửa, xóa được) và camera người nhà chia sẻ cho bạn (chỉ xem)')}
        extra={<Button type="primary" icon={<PlusOutlined />} onClick={() => open('new')}>{t('Thêm camera')}</Button>} />
      {!admin && !isLoading && cams.length === 0 && (
        <Alert type="info" showIcon style={{ marginBottom: 16 }} message={t('Bạn chưa có camera nào')}
          description={t('Bấm "Thêm camera" và nhập địa chỉ RTSP của camera IP trong nhà (xem trong ứng dụng của hãng camera), hoặc nhập mã mời người nhà gửi ở Trang chủ.')} />
      )}
      <Card><Table rowKey="id" columns={columns} dataSource={cams} loading={isLoading} pagination={false} tableLayout="fixed" /></Card>
      <InviteModal cameras={inviteFor ? [inviteFor] : null} onClose={() => setInviteFor(null)} />

      <Modal open={!!editing} title={editing === 'new' ? t('Thêm camera') : t('Sửa camera')} width={720} okText={t('Lưu')} cancelText={t('Hủy')}
        confirmLoading={save.isPending} onOk={() => form.submit()} onCancel={() => setEditing(null)} destroyOnHidden>
        <Form form={form} layout="vertical" onFinish={(v) => save.mutate(v)} requiredMark="optional">
          <Row gutter={16}>
            <Col xs={24} md={12}><Form.Item name="name" label={t('Tên camera')} rules={[{ required: true, message: t('Nhập tên') }]}><Input placeholder={t('Phòng ngủ ông bà')} /></Form.Item></Col>
            <Col xs={24} md={12}><Form.Item name="location" label={t('Vị trí')}><Input placeholder={t('Tầng 2')} /></Form.Item></Col>
          </Row>
          <Form.Item name="source_url" label={t('Nguồn video')} rules={[{ required: true, message: t('Nhập nguồn') }]}
            extra={admin ? t('0 = webcam của máy chạy worker - rtsp://user:pass@ip:554/stream - đường dẫn file video - replay:<file .pkl> (phát lại keypoint đã lưu)')
              : t('Địa chỉ RTSP của camera IP, ví dụ rtsp://admin:matkhau@192.168.1.10:554/stream1 (xem trong ứng dụng của hãng camera), hoặc 0 = webcam của máy chủ')}>
            <Input className="mono" placeholder="rtsp://admin:matkhau@192.168.1.10:554/stream1" />
          </Form.Item>
          {admin && <Row gutter={16}>
            <Col xs={24} md={8}>
              <Form.Item name="threshold" label={t('Ngưỡng cảnh báo')} extra={t('Để trống = ngưỡng của mô hình (0,65)')}>
                <InputNumber min={0.05} max={0.99} step={0.05} style={{ width: '100%' }} placeholder="0.65" />
              </Form.Item>
            </Col>
            <Col xs={24} md={8}>
              <Form.Item name="confirm_seconds" label={t('Thời gian xác nhận tư thế (giây)')} extra={t('0 = báo ngay khi nghi ngã')}>
                <InputNumber min={0} max={10} step={0.5} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
            <Col xs={24} md={8}>
              <Form.Item name="confirm_rule" label={t('Quy tắc xác nhận')}>
                <Radio.Group optionType="button" options={[{ value: 'k', label: t('K (khuyến nghị)') }, { value: 'v0', label: t('V0 (cũ)') }]} />
              </Form.Item>
            </Col>
          </Row>}
          <Space size={32}>
            <Form.Item name="enabled" label={t('Bật camera')} valuePropName="checked"><Switch /></Form.Item>
            <Form.Item name="privacy_mode" label={t('Chế độ riêng tư')} valuePropName="checked" tooltip={t('Chỉ hiển thị / lưu khung xương, không có hình ảnh thật')}><Switch /></Form.Item>
          </Space>
          <Form.Item name="note" label={t('Ghi chú')}><Input.TextArea rows={2} /></Form.Item>
          {admin && <Alert type="info" showIcon message={t('Xác nhận 1,5 s với quy tắc K: trên test ngoài phát hiện 338/357 cú ngã, báo nhầm 27/424 video sinh hoạt (báo ngay: 339/357 - 52/424).')} />}
        </Form>
      </Modal>
    </>
  )
}
