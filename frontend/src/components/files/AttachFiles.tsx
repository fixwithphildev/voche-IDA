import { useRef } from 'react';
import { Loader2, Paperclip } from 'lucide-react';
import type { Attachments } from '../../hooks/useAttachments';
import { MAX_FILES } from '../../utils/attachments';
import { Button } from '../ui/button';
import { ChosenFiles } from './ChosenFiles';

/** The files that go along with a text: a list, and a button to add some. */
export function AttachFiles({ attachments, disabled, describedBy }: { attachments: Attachments; disabled?: boolean; describedBy?: string }) {
  const { accept, files, setFiles, add, preparing } = attachments;
  const picker = useRef<HTMLInputElement>(null);
  return (
    <>
      <ChosenFiles files={files} onChange={setFiles} />
      <input
        ref={picker} type="file" multiple accept={accept} className="hidden" aria-hidden="true" tabIndex={-1}
        onChange={e => {
          const chosen = Array.from(e.target.files ?? []);
          e.target.value = ''; // so that the same file can be chosen again
          add(chosen);
        }}
      />
      <Button
        type="button" variant="outline" size="sm" className="cursor-pointer" aria-describedby={describedBy}
        disabled={disabled || preparing || files.length >= MAX_FILES} onClick={() => picker.current?.click()}
      >
        {preparing ? <Loader2 className="animate-spin" /> : <Paperclip />} Attach files
      </Button>
    </>
  );
}
