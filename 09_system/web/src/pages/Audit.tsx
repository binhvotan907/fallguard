import { Card, Select, Table, Tag, Tooltip } from 'antd'
import dayjs from 'dayjs'
import { useState } from 'react'
import { useAudit } from '../api/hooks'
import type { AuditEntry } from '../api/types'
import { PageHeader } from '../components/common'
import { AUDIT_ACTION, fmtTime } from '../utils/format'
import { t } from '../i18n'

export default function AuditPage() {
  const [page, setPage] = useState(1)
  const [action, setAction] = useState<string | undefined>()
  const { data, isFetching } = useAudit(page, action)
  return (
    <>
      <PageHeader eyebrow={t('Quản trị')} title={t('Nhật ký hệ thống')} subtitle={t('Ai đã làm gì, lúc nào (đăng nhập, thay đổi camera, người dùng, triển khai mô hình)')}
        extra={<Select allowClear placeholder={t('Lọc theo nhóm')} style={{ width: 200 }} value={action} onChange={(v) => { setAction(v); setPage(1) }}
          options={[{ value: 'auth.', label: t('Đăng nhập / mật khẩu') }, { value: 'camera.', label: t('Camera') }, { value: 'user.', label: t('Người dùng') }, { value: 'model.', label: t('Mô hình') }, { value: 'alert.', label: t('Cảnh báo') }]} />} />
      <Card>
        <Table<AuditEntry> rowKey="id" dataSource={data?.items} loading={isFetching && !data} size="small" tableLayout="fixed" scroll={{ x: 680 }}
          pagination={{ current: page, pageSize: 30, total: data?.total, onChange: setPage, showSizeChanger: false }}
          columns={[
            { title: t('Thời gian'), dataIndex: 'at', width: 150, render: (v: string) => (
              <Tooltip title={fmtTime(v)}><span className="nowrap">{dayjs(v).format('HH:mm:ss')} <span className="cell-sub">{dayjs(v).format('DD/MM')}</span></span></Tooltip>) },
            { title: t('Người thực hiện'), key: 'u', width: 170, ellipsis: true, render: (_, r) => r.user?.full_name ?? t('Hệ thống') },
            { title: t('Hành động'), dataIndex: 'action', width: 200, render: (a: string) => <Tag style={{ maxWidth: '100%', overflow: 'hidden', textOverflow: 'ellipsis' }}>{AUDIT_ACTION[a] ?? a}</Tag> },
            { title: t('Đối tượng'), dataIndex: 'target', width: 130, responsive: ['md'], ellipsis: true, render: (t) => <span className="mono">{t ?? '-'}</span> },
            { title: t('Chi tiết'), dataIndex: 'detail', render: (d: object) => Object.keys(d ?? {}).length ? (
              <Tooltip title={<pre className="mono" style={{ margin: 0, fontSize: 11.5, whiteSpace: 'pre-wrap' }}>{JSON.stringify(d, null, 2)}</pre>} placement="topLeft">
                <span className="mono cell-ellipsis">{JSON.stringify(d)}</span></Tooltip>) : '' },
          ]} />
      </Card>
    </>
  )
}
