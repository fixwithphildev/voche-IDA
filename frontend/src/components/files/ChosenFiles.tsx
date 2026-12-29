import { FileText, X } from 'lucide-react';
import { fileSize } from '../../utils/requests';

/** The files someone is about to send. */
export function ChosenFiles({ files, onChange }: { files: File[]; onChange: (files: File[]) => void }) {
  if (files.length === 0) return null;
  return (
    <ul className="space-y-1" aria-label="Files to send">
      {files.map((file, index) => (
        <li key={`${file.name}-${index}`} className="flex items-center gap-2 rounded-lg border border-border px-3 py-1 text-sm">
          <FileText size={16} className="text-muted-foreground shrink-0" aria-hidden="true" />
          <span className="flex-1 truncate">{file.name}</span>
          <span className="shrink-0 text-xs text-muted-foreground">{fileSize(file.size)}</span>
          <button
            type="button"
            className="p-1 rounded hover:bg-muted cursor-pointer"
            aria-label={`Remove ${file.name}`}
            onClick={() => onChange(files.filter((_, i) => i !== index))}
          >
            <X size={14} />
          </button>
        </li>
      ))}
    </ul>
  );
}
