import { theme } from 'antd'
import type { ThemeConfig } from 'antd'

export const uiTheme = {
  algorithm: theme.defaultAlgorithm,
  token: {
    colorPrimary: '#005ce6',
    colorInfo: '#005ce6',
    colorLink: '#005ce6',
    colorLinkHover: '#005ce6',
    colorLinkActive: '#005ce6',
    fontSize: 12,
    borderRadius: 8,
    fontFamily: 'var(--font-sans)',
    colorBorder: '#e6edf5',
    colorBgLayout: '#ffffff',
    colorText: '#0f172a',
    colorTextSecondary: '#64748b',
    colorTextTertiary: '#475569',
    colorTextPlaceholder: '#64748b',
    controlHeight: 34,
  },
  components: {
    Table: {
      headerBorderRadius: 0,
    },
    Button: {
      borderRadius: 8,
      primaryShadow: '0 8px 18px rgba(22, 119, 255, 0.14)',
    },
    Input: {
      borderRadius: 8,
      activeBorderColor: '#1677ff',
      hoverBorderColor: '#b9d7ff',
    },
    Layout: {
      bodyBg: '#ffffff',
      headerBg: '#ffffff',
      siderBg: '#fbfdff',
      triggerBg: '#fbfdff',
    },
    Menu: {
      itemBg: '#fbfdff',
      itemColor: '#475569',
      itemHoverBg: '#f1f5f9',
      itemHoverColor: '#1677ff',
      itemSelectedBg: '#eaf4ff',
      itemSelectedColor: '#1677ff',
    },
    Tag: {
      borderRadiusSM: 999,
    },
  },
} satisfies ThemeConfig
