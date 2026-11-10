import { DeleteOutlined, PlusOutlined } from '@ant-design/icons'
import { Button, Col, Form, Input, InputNumber, Modal, Row, Space, Typography } from 'antd'
import { useEffect } from 'react'
import { api } from '../api/client'
import { useAction, useCareProfile } from '../api/hooks'
import type { CareProfile } from '../api/types'
import { t } from '../i18n'

/** Hồ sơ người được chăm sóc ở một camera - hiện trên màn hình báo động để người nhà gọi / đến ngay. */
export function CareProfileModal({ cameraId, cameraName, onClose }: { cameraId: number | null; cameraName?: string; onClose: () => void }) {
  const [form] = Form.useForm<CareProfile>()
  const { data } = useCareProfile(cameraId)
  const save = useAction((v: CareProfile) => api.put(`/api/cameras/${cameraId}/profile`, v), {
    success: t('Đã lưu hồ sơ'), invalidate: [['family'], ['profile', cameraId]], onSuccess: onClose,
  })
  useEffect(() => {
    if (cameraId != null && data) form.setFieldsValue({ ...data, contacts: data.contacts ?? [] })
  }, [cameraId, data, form])

  return (
    <Modal open={cameraId != null} onCancel={onClose} title={<>{t('Hồ sơ người được chăm sóc')}{cameraName && <Typography.Text type="secondary" style={{ fontWeight: 400 }}> - {cameraName}</Typography.Text>}</>}
      okText={t('Lưu')} cancelText={t('Hủy')} onOk={() => form.submit()} confirmLoading={save.isPending} width={620} destroyOnHidden>
      <Typography.Paragraph type="secondary" style={{ fontSize: 13 }}>
        {t('Thông tin này hiện ngay trên màn hình báo động khi có té ngã, để người nhận cảnh báo biết gọi cho ai và đến đâu.')}
      </Typography.Paragraph>
      <Form form={form} layout="vertical" requiredMark={false} onFinish={(v) => save.mutate({ ...v, contacts: v.contacts ?? [] })}>
        <Row gutter={12}>
          <Col xs={24} sm={14}><Form.Item name="person_name" label={t('Họ tên')}><Input placeholder={t('Ví dụ: Bà Nguyễn Thị Hoa')} /></Form.Item></Col>
          <Col xs={12} sm={4}><Form.Item name="birth_year" label={t('Năm sinh')}><InputNumber min={1900} max={2100} style={{ width: '100%' }} /></Form.Item></Col>
          <Col xs={12} sm={6}><Form.Item name="phone" label={t('Điện thoại')}><Input inputMode="tel" /></Form.Item></Col>
        </Row>
        <Form.Item name="address" label={t('Địa chỉ')}><Input placeholder={t('Số nhà, đường, phường, quận')} /></Form.Item>
        <Form.Item name="medical_notes" label={t('Ghi chú sức khỏe')}>
          <Input.TextArea rows={2} placeholder={t('Bệnh nền, thuốc đang dùng, dị ứng... (giúp nhân viên cấp cứu)')} />
        </Form.Item>
        <Typography.Text strong>{t('Người liên hệ khẩn cấp')}</Typography.Text>
        <Form.List name="contacts">
          {(fields, { add, remove }) => (
            <div style={{ marginTop: 8 }}>
              {fields.map((f) => (
                <Space key={f.key} align="start" style={{ display: 'flex' }} wrap>
                  <Form.Item name={[f.name, 'name']} rules={[{ required: true, message: t('Nhập tên') }]}><Input placeholder={t('Tên')} style={{ width: 170 }} /></Form.Item>
                  <Form.Item name={[f.name, 'relation']}><Input placeholder={t('Quan hệ (con, hàng xóm...)')} style={{ width: 170 }} /></Form.Item>
                  <Form.Item name={[f.name, 'phone']} rules={[{ required: true, message: t('Nhập số điện thoại') }]}><Input placeholder={t('Điện thoại')} inputMode="tel" style={{ width: 150 }} /></Form.Item>
                  <Button type="text" danger icon={<DeleteOutlined />} onClick={() => remove(f.name)} />
                </Space>
              ))}
              <Button icon={<PlusOutlined />} onClick={() => add({ name: '', phone: '', relation: '' })} disabled={fields.length >= 10}>{t('Thêm người liên hệ')}</Button>
            </div>
          )}
        </Form.List>
        <Form.Item name="emergency_number" label={t('Số cấp cứu')} style={{ marginTop: 16, maxWidth: 160 }} initialValue="115"><Input /></Form.Item>
      </Form>
    </Modal>
  )
}
