import { useEffect, useState, type FormEvent } from 'react';
import { Button } from '../ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '../ui/dialog';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { useChangeRole } from '../../hooks/useCommunitySpaces';
import type { SpaceMember } from '../../services/communitySpaceService';
import { today } from './spaceInfo';

/** Until when a guest can read here: a speaker, a funder or a reviewer often comes for some weeks only. */
export function GuestLastDay({ slug, guest, onClose }: { slug: string; guest: SpaceMember | null; onClose: () => void }) {
  const [day, setDay] = useState('');
  const change = useChangeRole(slug);

  useEffect(() => { if (guest) setDay(guest.guest_until ?? ''); }, [guest?.user_id]);

  const save = (guestUntil: string | null) => {
    if (guest && !change.isPending) change.mutate({ userId: guest.user_id, role: 'guest', guestUntil }, { onSuccess: onClose });
  };
  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (day) save(day);
  };

  return (
    <Dialog open={!!guest} onOpenChange={next => { if (!next && !change.isPending) onClose(); }}>
      <DialogContent className="sm:max-w-[440px]">
        <DialogHeader>
          <DialogTitle className="break-words">Last day of {guest?.display_name}</DialogTitle>
          <DialogDescription>After this day they are no longer in this community. We tell them now, and again when it is over.</DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="guest-last-day">Last day</Label>
            <Input id="guest-last-day" type="date" required min={today()} max="2099-12-31" value={day} onChange={e => setDay(e.target.value)} className="w-full sm:max-w-[200px]" />
          </div>
          <DialogFooter className="gap-2">
            {guest?.guest_until
              ? <Button type="button" variant="outline" className="cursor-pointer" onClick={() => save(null)} disabled={change.isPending}>No last day</Button>
              : <Button type="button" variant="outline" className="cursor-pointer" onClick={onClose} disabled={change.isPending}>Cancel</Button>}
            <Button type="submit" className="cursor-pointer" disabled={!day || change.isPending}>Save</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
