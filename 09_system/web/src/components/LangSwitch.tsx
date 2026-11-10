import { CheckOutlined, GlobalOutlined } from '@ant-design/icons'
import { Button, Dropdown, Tooltip } from 'antd'
import { t, useI18n, type Lang } from '../i18n'

const LANGS: { key: Lang; label: string; short: string }[] = [
  { key: 'vi', label: 'Tiếng Việt', short: 'VI' },
  { key: 'en', label: 'English', short: 'EN' },
]

/** Nút đổi ngôn ngữ (VI / EN) dùng ở thanh trên cùng và trang đăng nhập. */
export function LangSwitch({ bordered }: { bordered?: boolean }) {
  const { lang, setLang } = useI18n()
  return (
    <Dropdown trigger={['click']} placement="bottomRight" menu={{
      selectedKeys: [lang],
      items: LANGS.map((l) => ({
        key: l.key, label: <span style={{ display: 'inline-flex', gap: 10, alignItems: 'center', minWidth: 120 }}>{l.label}{lang === l.key && <CheckOutlined style={{ marginLeft: 'auto', color: 'var(--primary)' }} />}</span>,
        onClick: () => setLang(l.key),
      })),
    }}>
      <Tooltip title={t('Ngôn ngữ')} placement="bottom">
        <Button type={bordered ? 'default' : 'text'} className={bordered ? undefined : 'top-btn lang-btn'} icon={<GlobalOutlined />}
          style={{ width: 'auto', paddingInline: 8, fontWeight: 650, fontSize: 12 }}>
          {LANGS.find((l) => l.key === lang)?.short}
        </Button>
      </Tooltip>
    </Dropdown>
  )
}
