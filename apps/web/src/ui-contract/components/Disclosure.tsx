import type { ReactNode } from 'react'
import { DownOutlined } from '@ant-design/icons'
import { Collapse } from 'antd'
import clsx from 'clsx'

export function Disclosure({ label, children, className }: { label: string; children: ReactNode; className?: string }) {
  return (
    <Collapse
      ghost
      className={clsx('ui-disclosure', className)}
      expandIcon={({ isActive }) => <DownOutlined aria-hidden="true" rotate={isActive ? 180 : 0} />}
      items={[{ key: 'content', label, children, forceRender: true }]}
    />
  )
}
