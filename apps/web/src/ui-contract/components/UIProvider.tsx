import type { ReactNode } from 'react'
import { App, ConfigProvider } from 'antd'
import zhCN from 'antd/locale/zh_CN'
import { uiTheme } from './theme'
import './styles.css'

export function UIProvider({ children }: { children: ReactNode }) {
  return <ConfigProvider locale={zhCN} theme={uiTheme}><App>{children}</App></ConfigProvider>
}
