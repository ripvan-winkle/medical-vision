import { Table as AntTable, type TableProps } from 'antd'
import clsx from 'clsx'

export function Table<Row extends object>({
  columns,
  className,
  ...props
}: TableProps<Row>) {
  return (
    <AntTable<Row>
      {...props}
      className={clsx('ui-data-table', className)}
      tableLayout="fixed"
      columns={columns?.map(column => ({
        ellipsis: { showTitle: true },
        ...column,
      }))}
    />
  )
}
