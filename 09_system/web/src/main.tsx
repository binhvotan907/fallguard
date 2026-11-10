import '@ant-design/v5-patch-for-react-19'
import '@fontsource-variable/mona-sans'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { App as AntApp, ConfigProvider } from 'antd'
import enUS from 'antd/locale/en_US'
import viVN from 'antd/locale/vi_VN'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import App from './App'
import { AuthProvider } from './auth/AuthContext'
import { LangProvider, useI18n } from './i18n'
import { RealtimeProvider } from './realtime/RealtimeProvider'
import { ThemeModeProvider } from './theme'
import './styles.css'
import './styles-extra.css'

const qc = new QueryClient({
  defaultOptions: { queries: { staleTime: 10_000, retry: 1, refetchOnWindowFocus: true } },
})

function Root() {
  const { lang } = useI18n()
  return (
    <ThemeModeProvider>
      {(theme) => (
        <ConfigProvider locale={lang === 'en' ? enUS : viVN} theme={theme}>
          <AntApp>
            <BrowserRouter>
              <AuthProvider>
                <RealtimeProvider>
                  {/* key: đổi ngôn ngữ → vẽ lại toàn bộ giao diện (giữ đăng nhập, kết nối realtime, cache dữ liệu) */}
                  <App key={lang} />
                </RealtimeProvider>
              </AuthProvider>
            </BrowserRouter>
          </AntApp>
        </ConfigProvider>
      )}
    </ThemeModeProvider>
  )
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={qc}>
      <LangProvider>
        <Root />
      </LangProvider>
    </QueryClientProvider>
  </StrictMode>,
)
