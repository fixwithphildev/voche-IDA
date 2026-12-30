import { useState } from 'react';
import { withChosen } from '../utils/attachments';

/** The files someone is about to send. accept: which kinds, from utils/attachments. For <AttachFiles>. */
export function useAttachments(accept: string) {
  const [files, setFiles] = useState<File[]>([]);
  const [preparing, setPreparing] = useState(false);

  const add = async (chosen: File[]) => {
    setPreparing(true);
    try {
      setFiles(await withChosen(files, chosen, accept));
    } finally {
      setPreparing(false);
    }
  };

  return { accept, files, setFiles, add, preparing, clear: () => setFiles([]) };
}

export type Attachments = ReturnType<typeof useAttachments>;
