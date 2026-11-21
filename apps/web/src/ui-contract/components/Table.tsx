import { ArrowDownOutlined, ArrowUpOutlined } from '@ant-design/icons'
import { Table as AntTable, type TablePaginationConfig, type TableProps } from 'antd'
import clsx from 'clsx'

export const defaultTablePageSize = 20

const tablePagination: TablePaginationConfig = {
  defaultPageSize: defaultTablePageSize,
  showSizeChanger: true,
  pageSizeOptions: [10, 20, 50, 100],
  showQuickJumper: true,
  itemRender: (_page, type, original) => {
    if (type !== 'prev' && type !== 'next') return original
    const previous = type === 'prev'
    return <button type="button" className="ant-pagination-item-link" aria-label={previous ? '上一页' : '下一页'} tabIndex={-1}>
      {previous ? <ArrowUpOutlined aria-hidden="true" /> : <ArrowDownOutlined aria-hidden="true" />}
    </button>
  },
}

export function Table<Row extends object>({
  columns,
  className,
  pagination,
  ...props
}: TableProps<Row>) {
  return (
    <AntTable<Row>
      {...props}
      className={clsx('ui-data-table', className)}
      tableLayout="fixed"
      pagination={pagination === false ? false : { ...tablePagination, ...pagination }}
      columns={columns?.map(column => ({
        ellipsis: { showTitle: true },
        ...column,
      }))}
    />
  )
}
