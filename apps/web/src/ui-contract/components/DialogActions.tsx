import type { ReactNode } from 'react'

export function DialogActions({ cancel, children }: { cancel?: ReactNode; children: ReactNode }) {
  return <div className="ui-dialog-actions">{cancel}{children}</div>
}
