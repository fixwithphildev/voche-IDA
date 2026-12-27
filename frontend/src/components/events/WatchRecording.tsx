import type { ComponentProps } from 'react';
import { PlayCircle } from 'lucide-react';
import { Button } from '../ui/button';
import { siteName } from '../../utils/events';

/** Opens the video where it is kept. Nothing of that site is loaded before someone clicks. */
export function WatchRecording({ link, ...props }: { link: string } & ComponentProps<typeof Button>) {
  return (
    <Button asChild {...props}>
      <a href={link} target="_blank" rel="noopener noreferrer" onClick={e => e.stopPropagation()}>
        <PlayCircle size={18} /> Watch recording
        <span className="sr-only"> (opens {siteName(link)} in a new tab)</span>
      </a>
    </Button>
  );
}
