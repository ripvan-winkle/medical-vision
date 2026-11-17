import { useRef } from 'react'
import type { DragEvent, ReactNode, Ref } from 'react'
import { Upload } from 'antd'
import type { UploadRef } from 'antd/es/upload'
import { LoaderCircle, UploadCloud } from 'lucide-react'

interface UploadZoneProps {
  accept?: string
  label: string
  hint: ReactNode
  pendingHint?: ReactNode
  pending?: boolean
  disabled?: boolean
  pickerOnly?: boolean
  pickerRef?: Ref<HTMLButtonElement>
  onFile: (file: File) => void
}

export function UploadZone({
  accept, label, hint, pendingHint, pending, disabled, pickerOnly, pickerRef, onFile,
}: UploadZoneProps) {
  const uploadRef = useRef<UploadRef>(null)
  const unavailable = disabled || pending

  return (
    <div className="ui-upload-zone" onDragOverCapture={pickerOnly ? (event: DragEvent) => {
      event.preventDefault()
      event.dataTransfer.dropEffect = unavailable ? 'none' : 'copy'
    } : undefined}
      onDropCapture={pickerOnly ? (event: DragEvent) => {
        event.preventDefault()
        event.stopPropagation()
        if (!unavailable && event.dataTransfer.files.length === 1) onFile(event.dataTransfer.files[0])
      } : undefined}>
      <Upload.Dragger ref={uploadRef} className="knowledge-upload-dragger" accept={accept}
        disabled={unavailable} multiple={false} maxCount={1} showUploadList={false}
        hasControlInside={pickerOnly ?? false} openFileDialogOnClick={!pickerOnly}
        aria-label={pickerOnly ? undefined : label}
        beforeUpload={file => {
          onFile(file)
          return Upload.LIST_IGNORE
        }}>
        <p className="ant-upload-drag-icon" aria-hidden="true">
          {pending ? <LoaderCircle size={28} /> : <UploadCloud size={28} />}
        </p>
        <p className="ant-upload-hint" role={pending ? 'status' : undefined}>
          {pending ? pendingHint ?? hint : hint}
        </p>
      </Upload.Dragger>
      {pickerOnly && (
        <button ref={pickerRef} type="button" className="ui-upload-picker" aria-label={label} disabled={unavailable}
          onClick={() => uploadRef.current?.nativeElement?.querySelector<HTMLInputElement>('input[type="file"]')?.click()} />
      )}
    </div>
  )
}
