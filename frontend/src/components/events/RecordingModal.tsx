import { useState, type FormEvent, type ReactNode } from 'react';
import { Loader2 } from 'lucide-react';
import { Button } from '../ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from '../ui/dialog';
import { NO_RECORDING, RecordingFields, recordingReady } from './RecordingFields';
import { useSetRecording } from '../../hooks/useEvents';
import type { Event } from '../../types/db';

/** For those who run the event: add the link to its recording, or correct it. */
export function RecordingModal({ event, children }: { event: Event; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const [recording, setRecording] = useState(NO_RECORDING);
  const save = useSetRecording(event.event_id);
  const changing = !!event.recording_link;

  const handleOpen = (next: boolean) => {
    if (save.isPending) return;
    if (next) setRecording({ link: event.recording_link ?? '', agreed: false });
    setOpen(next);
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!recordingReady(recording) || save.isPending) return;
    save.mutate(recording.link.trim(), { onSuccess: () => setOpen(false) });
  };

  return (
    <Dialog open={open} onOpenChange={handleOpen}>
      <DialogTrigger asChild>{children}</DialogTrigger>
      <DialogContent className="sm:max-w-[480px]">
        <DialogHeader>
          <DialogTitle>{changing ? 'Change the recording' : 'Add the recording'}</DialogTitle>
          <DialogDescription>
            {changing
              ? 'People see the new link at once.'
              : `${event.community_name ? `The people in ${event.community_name}` : 'Everyone'} can watch it. The people who registered get a notification.`}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="space-y-4">
          <RecordingFields value={recording} onChange={setRecording} space={event.community_name} />
          <DialogFooter className="gap-2">
            <Button type="button" variant="outline" className="cursor-pointer" onClick={() => handleOpen(false)}>Cancel</Button>
            <Button type="submit" className="gap-2 cursor-pointer" disabled={!recordingReady(recording) || save.isPending}>
              {save.isPending && <Loader2 size={16} className="animate-spin" />} Save
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
