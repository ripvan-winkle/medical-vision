import type { ReactNode } from 'react'
import clsx from 'clsx'
import { Space, Typography } from 'antd'

export type PageKind = 'overview' | 'workspace' | 'management'

export function PageFrame({ kind, children, className }: { kind: PageKind; children: ReactNode; className?: string }) {
  return <div className={clsx('ui-page', `ui-page-${kind}`, className)}>{children}</div>
}

interface PageHeaderProps {
  title: string
  description?: ReactNode
  kicker?: ReactNode
  badge?: ReactNode
  actions?: ReactNode
  leading?: ReactNode
}

export function PageHeader({ title, description, kicker, badge, actions, leading }: PageHeaderProps) {
  return (
    <section className="studio-page-head">
      <div className="ui-page-heading-group">{leading}<div className="ui-page-heading">
        {kicker && <div className="ui-page-kicker">{kicker}</div>}
        <Typography.Title level={1} className="ui-page-title">{title}</Typography.Title>
        {description && <Typography.Paragraph className="ui-page-description">{description}</Typography.Paragraph>}
      </div></div>
      {badge}
      {actions && <Space className="ui-page-actions" wrap>{actions}</Space>}
    </section>
  )
}
