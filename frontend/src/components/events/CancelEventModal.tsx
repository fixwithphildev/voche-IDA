import { useState, type FormEvent, type ReactNode } from 'react';
import { Loader2 } from 'lucide-react';
import { Button } from '../ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from '../ui/dialog';
import { Label } from '../ui/label';
import { Textarea } from '../ui/textarea';
import { useCancelEvent } from '../../hooks/useEvents';
import type { Event } from '../../types/db';

/** For those who run the event: call it off. */
export function CancelEventModal({ event, onCancelled, children }: { event: Event; onCancelled: () => void; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState('');
  const cancel = useCancelEvent(event.event_id);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!cancel.isPending) cancel.mutate(reason.trim(), { onSuccess: onCancelled });
  };

  return (
    <Dialog open={open} onOpenChange={next => { if (!cancel.isPending) setOpen(next); }}>
      <DialogTrigger asChild>{children}</DialogTrigger>
      <DialogContent className="sm:max-w-[480px]">
        <DialogHeader>
          <DialogTitle>Cancel this event?</DialogTitle>
          <DialogDescription>
            Everyone who registered gets a notification. The event stays on VOCHE, marked as cancelled. You can't undo this.
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="cancel-reason">Why? (you can leave this empty)</Label>
            <Textarea
              id="cancel-reason"
              value={reason}
              onChange={e => setReason(e.target.value)}
              maxLength={500}
              className="resize-none min-h-[80px]"
              aria-describedby="cancel-reason-help"
            />
            <p id="cancel-reason-help" className="text-xs text-muted-foreground">Everyone who can see the event can read this.</p>
          </div>
          <DialogFooter className="gap-2">
            <Button type="button" variant="outline" className="cursor-pointer" onClick={() => setOpen(false)} disabled={cancel.isPending}>Keep the event</Button>
            <Button type="submit" variant="destructive" className="gap-2 cursor-pointer" disabled={cancel.isPending}>
              {cancel.isPending && <Loader2 size={16} className="animate-spin" />} Yes, cancel it
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
