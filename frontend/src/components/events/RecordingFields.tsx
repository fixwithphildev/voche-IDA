import { useState } from 'react';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { recordingLinkError } from '../../utils/events';

export interface Recording {
  link: string;
  agreed: boolean;
}

export const NO_RECORDING: Recording = { link: '', agreed: false };

export const recordingReady = ({ link, agreed }: Recording) => agreed && !!link.trim() && !recordingLinkError(link.trim());

/** The link to a video, and the promise that the people in it know. */
export function RecordingFields({ value, onChange, space }: {
  value: Recording; onChange: (value: Recording) => void; space?: string | null; // the community, when it is for one
}) {
  const link = value.link.trim();
  const [typing, setTyping] = useState(false); // no red text about a link that is only half written
  const error = link && !typing ? recordingLinkError(link) : null;
  return (
    <div className="space-y-3">
      <div className="space-y-2">
        <Label htmlFor="recording-link">Link to the recording</Label>
        <Input
          id="recording-link"
          type="url"
          value={value.link}
          onChange={e => { setTyping(true); onChange({ ...value, link: e.target.value }); }}
          onBlur={() => setTyping(false)}
          maxLength={500}
          placeholder="https://..."
          aria-invalid={!!error}
          aria-describedby="recording-link-help"
        />
        <p id="recording-link-help" className={`text-xs ${error ? 'text-destructive' : 'text-muted-foreground'}`} role={error ? 'alert' : undefined}>
          {error ?? 'For example on YouTube, Vimeo or Zoom. Check that people can open it without your account.'}
        </p>
      </div>
      <label className="flex items-start gap-3 text-sm cursor-pointer">
        <input
          type="checkbox"
          checked={value.agreed}
          onChange={e => onChange({ ...value, agreed: e.target.checked })}
          className="mt-0.5 h-4 w-4 shrink-0 accent-[hsl(var(--primary))] cursor-pointer"
        />
        <span>The people you can see or hear in it know that {space ? `the people in ${space}` : 'everyone'} can watch it, and agreed.</span>
      </label>
    </div>
  );
}
