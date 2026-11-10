import { EyeInvisibleOutlined } from '@ant-design/icons'
import { Alert, Button, DatePicker, Form, Input, Modal, Select, Slider } from 'antd'
import dayjs, { type Dayjs } from 'dayjs'
import { useState } from 'react'
import { api } from '../api/client'
import { useAction, useCameras } from '../api/hooks'
import { t } from '../i18n'

interface Values { camera_id: number; start: Dayjs; duration: number; note?: string }

/** Nút "Báo bỏ sót": có người ngã nhưng hệ thống không cảnh báo → lưu đoạn keypoint làm dữ liệu tái huấn luyện. */
export function MissedReportButton({ cameraId, block }: { cameraId?: number; block?: boolean }) {
  const [open, setOpen] = useState(false)
  const [form] = Form.useForm<Values>()
  const { data: cams = [] } = useCameras()
  const send = useAction((v: Values) => api.post('/api/alerts/missed', {
    camera_id: v.camera_id, start_at: v.start.toISOString(), end_at: v.start.add(v.duration, 'second').toISOString(), note: v.note || null,
  }), { success: t('Đã ghi nhận bỏ sót - đoạn keypoint sẽ được lưu làm dữ liệu tái huấn luyện'), invalidate: [['alerts'], ['retrain']],
    onSuccess: () => { setOpen(false); form.resetFields() } })

  return (
    <>
      <Button icon={<EyeInvisibleOutlined />} block={block} onClick={() => {
        form.setFieldsValue({ camera_id: cameraId ?? cams[0]?.id, start: dayjs().subtract(20, 'second'), duration: 3 })
        setOpen(true)
      }}>{t('Báo bỏ sót')}</Button>
      <Modal open={open} title={t('Báo bỏ sót té ngã')} okText={t('Gửi báo cáo')} cancelText={t('Hủy')} destroyOnHidden
        confirmLoading={send.isPending} onCancel={() => setOpen(false)} onOk={() => void form.validateFields().then((v) => send.mutate(v))}>
        <Alert type="info" showIcon style={{ marginBottom: 16 }}
          message={t('Dùng khi có người ngã nhưng hệ thống không cảnh báo. Camera chỉ giữ keypoint khoảng 90 giây gần nhất, nên hãy báo ngay sau khi phát hiện.')} />
        <Form form={form} layout="vertical" requiredMark={false}>
          <Form.Item name="camera_id" label={t('Camera')} rules={[{ required: true }]}>
            <Select options={cams.map((c) => ({ value: c.id, label: `${c.name}${c.location ? ` - ${c.location}` : ''}` }))} />
          </Form.Item>
          <Form.Item name="start" label={t('Thời điểm bắt đầu ngã')} rules={[{ required: true }]}>
            <DatePicker showTime={{ format: 'HH:mm:ss' }} format="DD/MM/YYYY HH:mm:ss" style={{ width: '100%' }}
              disabledDate={(d) => d.isAfter(dayjs())} />
          </Form.Item>
          <Form.Item name="duration" label={t('Kéo dài khoảng (giây)')}>
            <Slider min={1} max={15} marks={{ 1: '1', 3: '3', 5: '5', 10: '10', 15: '15' }} />
          </Form.Item>
          <Form.Item name="note" label={t('Ghi chú')}>
            <Input.TextArea rows={2} maxLength={500} placeholder={t('Ví dụ: ngã ở góc phòng, bị bàn che một phần')} />
          </Form.Item>
        </Form>
      </Modal>
    </>
  )
}
