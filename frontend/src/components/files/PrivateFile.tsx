import { useState } from 'react';
import { Download, FileText, Image, Loader2 } from 'lucide-react';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { downloadPrivateFile, openPrivateFile, type PrivateLink } from '../../lib/privateLinks';
import { cn } from '../../lib/utils';
import type { MessageFile } from '../../types/messaging';
import { fileSize } from '../../utils/requests';

/** A file of a message. It is only loaded when someone opens it: pictures and PDFs in a new tab, the others are downloaded. */
export function PrivateFile({ file, load, className }: { file: MessageFile; load: () => Promise<PrivateLink>; className?: string }) {
  const { handleError } = useErrorHandler();
  const [busy, setBusy] = useState(false);
  const opens = file.content_type.startsWith('image/') || file.content_type === 'application/pdf';
  const Icon = busy ? Loader2 : file.content_type.startsWith('image/') ? Image : opens ? FileText : Download;
  const size = fileSize(file.file_size);

  const open = async () => {
    if (busy) return;
    setBusy(true);
    try {
      if (opens) await openPrivateFile(load);
      else downloadPrivateFile((await load()).url);
    } catch (error) {
      handleError(error, 'The file could not be opened.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <button type="button" onClick={open} aria-label={`${opens ? 'Open' : 'Download'} ${file.file_name}, ${size}`}
            title={file.file_name} className={cn('flex max-w-full items-center gap-2.5 rounded-lg border border-current/25 px-3 py-1.5 text-left text-sm cursor-pointer hover:underline', className)}>
      <Icon size={16} className={cn('shrink-0', busy && 'animate-spin')} aria-hidden="true" />
      <span className="min-w-0">
        <span className="line-clamp-2 font-medium [overflow-wrap:anywhere]">{file.file_name}</span>
        <span className="block text-xs">{size}</span>
      </span>
    </button>
  );
}
