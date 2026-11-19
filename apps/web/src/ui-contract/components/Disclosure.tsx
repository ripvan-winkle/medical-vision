import type { ReactNode } from 'react'
import { DownOutlined } from '@ant-design/icons'
import { Collapse } from 'antd'
import clsx from 'clsx'

export function Disclosure({ label, children, className, open, onOpenChange }: {
  label: string
  children: ReactNode
  className?: string
  open?: boolean
  onOpenChange?: (open: boolean) => void
}) {
  return (
    <Collapse
      ghost
      activeKey={open === undefined ? undefined : open ? ['content'] : []}
      onChange={keys => onOpenChange?.(keys.includes('content'))}
      className={clsx('ui-disclosure', className)}
      expandIcon={({ isActive }) => <DownOutlined aria-hidden="true" rotate={isActive ? 180 : 0} />}
      items={[{ key: 'content', label, children, forceRender: true }]}
    />
  )
}
