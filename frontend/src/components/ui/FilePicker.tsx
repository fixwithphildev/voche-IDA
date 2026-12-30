import { useRef } from 'react';
import { FileUp, Upload, X } from 'lucide-react';
import { fileSize } from '../../utils/requests';
import { Button } from './button';

/** Choose one file. current: the chosen one, or the one that is saved already. */
export function FilePicker({ current, accept, hint, error, onChoose, onRemove }: {
  current: { name: string; size?: number | null } | null;
  accept: string;
  hint: string; // which files, and how big
  error?: string | null;
  onChoose: (file: File) => void;
  onRemove: () => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const choose = () => input.current?.click();
  return (
    <div className="space-y-2">
      <input
        ref={input}
        type="file"
        accept={accept}
        className="sr-only"
        tabIndex={-1}
        aria-label="Choose a file to upload"
        onChange={e => {
          const file = e.target.files?.[0];
          e.target.value = ''; // so that the same file can be chosen again
          if (file) onChoose(file);
        }}
      />
      {current ? (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-border px-3 py-2">
          <FileUp size={18} className="shrink-0 text-primary-color" aria-hidden="true" />
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium">{current.name}</p>
            {!!current.size && <p className="text-xs text-muted-foreground">{fileSize(current.size)}</p>}
          </div>
          <Button type="button" variant="outline" size="sm" className="cursor-pointer" onClick={choose}>Replace</Button>
          <Button type="button" variant="ghost" size="icon" className="h-8 w-8 cursor-pointer" aria-label="Remove the file" onClick={onRemove}>
            <X size={16} />
          </Button>
        </div>
      ) : (
        <button
          type="button"
          onClick={choose}
          className="flex w-full cursor-pointer flex-col items-center gap-1 rounded-lg border border-dashed border-border px-4 py-5 text-sm transition-colors hover:bg-muted/50"
        >
          <Upload size={20} className="text-muted-foreground" aria-hidden="true" />
          <span className="font-medium">Choose a file</span>
          <span className="text-xs text-muted-foreground">{hint}</span>
        </button>
      )}
      {error && <p className="text-xs text-destructive" role="alert">{error}</p>}
    </div>
  );
}
