import { communityService } from '../../services/communityService';
import type { MessageFile } from '../../types/messaging';
import { PrivateFile } from '../files/PrivateFile';

/** The files of a post or a reply. */
export function PostFiles({ files, communityId, postId }: { files?: MessageFile[]; communityId: string; postId: string }) {
  if (!files?.length) return null;
  return (
    <ul className="flex flex-wrap gap-2" aria-label="Files">
      {files.map(file => (
        <li key={file.id} className="max-w-full"><PrivateFile file={file} load={() => communityService.fileLink(communityId, postId, file.id)} /></li>
      ))}
    </ul>
  );
}
