import { useState } from 'react'
import type { ReactNode, Ref } from 'react'
import { Avatar, Button, Drawer, Dropdown, Layout, Menu, Space, Typography } from 'antd'
import type { MenuProps } from 'antd'
import { PanelLeftClose, PanelLeftOpen } from 'lucide-react'
import { useIsMobileViewport } from './useIsMobileViewport'

const { Header, Sider, Content } = Layout

export interface ShellUser {
  initials: string
  name: string
  description?: ReactNode
  badges?: ReactNode
  actions?: MenuProps['items']
  onAction?: (key: string) => void
}

export interface AppShellProps {
  brand: string
  brandIcon: ReactNode
  title: string
  onTitleClick?: () => void
  items: MenuProps['items']
  selectedKey: string
  onNavigate: (key: string) => void
  headerCenter?: ReactNode
  headerActions?: ReactNode
  user?: ShellUser
  contentRef?: Ref<HTMLElement>
  children: ReactNode
}

function UserMenu({ user }: { user: ShellUser }) {
  const [open, setOpen] = useState(false)
  const items: MenuProps['items'] = [{
    key: 'profile',
    disabled: true,
    label: (
      <div className="app-user-card">
        <Space align="center" size={10}>
          <Avatar className="app-user-avatar" size={36}>{user.initials}</Avatar>
          <div>
            <Typography.Text strong>{user.name}</Typography.Text>
            {user.description && <Typography.Text type="secondary">{user.description}</Typography.Text>}
          </div>
        </Space>
        {user.badges && <Space wrap size={6}>{user.badges}</Space>}
      </div>
    ),
  }]

  if (user.actions?.length) items.push({ type: 'divider' }, ...user.actions)

  return (
    <Dropdown open={open} onOpenChange={setOpen} getPopupContainer={trigger => trigger.closest<HTMLElement>('.app-shell') ?? document.body} placement="bottomRight" trigger={['hover', 'click']} menu={{
      items,
      onClick: ({ key }) => {
        setOpen(false)
        user.onAction?.(key)
      },
    }}>
      <Button className="app-user-trigger" type="text" shape="circle" aria-haspopup="menu" aria-expanded={open} aria-label={`${user.name}的用户菜单`}>
        <Avatar className="app-user-avatar" size="small">{user.initials}</Avatar>
      </Button>
    </Dropdown>
  )
}

export function AppShell({
  brand, brandIcon, title, onTitleClick, items, selectedKey, onNavigate,
  headerCenter, headerActions, user, contentRef, children,
}: AppShellProps) {
  const [collapsed, setCollapsed] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)
  const mobile = useIsMobileViewport(768)
  const [wasMobile, setWasMobile] = useState(mobile)
  if (wasMobile !== mobile) {
    setWasMobile(mobile)
    setMobileOpen(false)
  }
  const brandRow = (compact: boolean) => (
    <div className="app-logo" aria-label={brand}>
      <span className="app-logo-mark" aria-hidden="true">{brandIcon}</span>
      {!compact && <span>{brand}</span>}
    </div>
  )
  const navigation = (
    <Menu theme="light" mode="inline" selectedKeys={[selectedKey]} items={items} onClick={({ key }) => {
      setMobileOpen(false)
      onNavigate(key)
    }} />
  )

  return (
    <Layout className={`app-shell${!mobile && collapsed ? ' app-shell-collapsed' : ''}`}>
      {!mobile && (
        <Sider className="app-sider" breakpoint="lg" collapsible collapsed={collapsed}
          width="var(--app-sider-width)" collapsedWidth="var(--app-sider-collapsed-width)"
          onBreakpoint={setCollapsed} trigger={null}>
          {brandRow(collapsed)}
          {navigation}
          <div className="app-sider-footer">
            <Button className="app-collapse-button" type="text" aria-label={collapsed ? '展开导航栏' : '收起导航栏'}
              aria-expanded={!collapsed} icon={collapsed ? <PanelLeftOpen size={18} /> : <PanelLeftClose size={18} />}
              onClick={() => setCollapsed(value => !value)} />
          </div>
        </Sider>
      )}
      <Layout className={`app-main-layout${mobile ? ' app-main-layout-mobile' : ''}`}>
        <Header className={`app-header${mobile ? ' app-header-mobile' : ''}`}>
          <div className="app-header-left">
            {mobile && (
              <Button className="app-mobile-nav-button" type="text" aria-label="打开导航菜单"
                aria-expanded={mobileOpen} icon={<PanelLeftOpen size={18} />} onClick={() => setMobileOpen(true)} />
            )}
            {onTitleClick
              ? <button className="app-header-title" type="button" onClick={onTitleClick}>{title}</button>
              : <span className="app-header-title">{title}</span>}
          </div>
          <div className="app-header-center">{headerCenter}</div>
          <div className="app-header-right">
            {(headerActions || user) && <span className="app-header-divider" aria-hidden="true" />}
            {headerActions}
            {user && <UserMenu user={user} />}
          </div>
        </Header>
        <Content ref={contentRef} className="app-content"><div className="app-content-inner">{children}</div></Content>
      </Layout>
      <Drawer getContainer={false} className="app-mobile-nav-drawer" closeIcon={null} onClose={() => setMobileOpen(false)}
        open={mobile && mobileOpen} placement="left" title={brandRow(false)} size="var(--app-drawer-width)">
        {navigation}
      </Drawer>
    </Layout>
  )
}
