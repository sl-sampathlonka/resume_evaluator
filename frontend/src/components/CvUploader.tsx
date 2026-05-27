const MAX_MB = 10
const MAX_FILES = 20
const ACCEPT = '.pdf,.png,.jpg,.jpeg,.webp,.docx,.txt'

type Props = {
  files: File[]
  onFilesChange: (files: File[]) => void
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export function CvUploader({ files, onFilesChange }: Props) {
  const addFiles = (incoming: FileList | null) => {
    if (!incoming) return
    const maxBytes = MAX_MB * 1024 * 1024
    const next = [...files]
    for (const f of Array.from(incoming)) {
      if (next.length >= MAX_FILES) break
      if (f.size > maxBytes) continue
      if (next.some((x) => x.name === f.name && x.size === f.size)) continue
      next.push(f)
    }
    onFilesChange(next)
  }

  const removeFile = (index: number) => {
    onFilesChange(files.filter((_, i) => i !== index))
  }

  return (
    <div className="field">
      <span className="field-label">CV files</span>
      <div
        className="file-drop"
        onDragOver={(e) => {
          e.preventDefault()
          e.currentTarget.classList.add('file-drop--active')
        }}
        onDragLeave={(e) => e.currentTarget.classList.remove('file-drop--active')}
        onDrop={(e) => {
          e.preventDefault()
          e.currentTarget.classList.remove('file-drop--active')
          addFiles(e.dataTransfer.files)
        }}
      >
        <input
          type="file"
          multiple
          accept={ACCEPT}
          onChange={(e) => addFiles(e.target.files)}
        />
        <div className="file-drop__inner">
          <p className="file-drop__title">Drop CVs here or click to browse</p>
          <p className="file-drop__sub">
            PDF, Word, TXT, PNG, JPG, WEBP — max {MAX_MB} MB each, up to {MAX_FILES} files
          </p>
        </div>
      </div>
      {files.length > 0 && (
        <ul className="file-list">
          {files.map((f, i) => (
            <li key={`${f.name}-${i}`} className="file-row">
              <div className="file-row__meta">
                <div className="file-row__name">{f.name}</div>
                <div className="field-note">{formatSize(f.size)}</div>
              </div>
              <button type="button" className="btn btn--sm btn--danger" onClick={() => removeFile(i)}>
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
