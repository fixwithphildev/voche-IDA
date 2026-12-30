import { useState, type FormEvent, type ReactNode } from 'react';
import { Loader2 } from 'lucide-react';
import { Button } from '../ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from '../ui/dialog';
import { Label } from '../ui/label';
import { Textarea } from '../ui/textarea';
import { useTakeOut } from '../../hooks/useResourceActions';
import type { Resource } from '../../types/db';

/** Take a resource out of the list. A moderator says why; whoever shared it doesn't have to. */
export function TakeOutModal({ resource, children }: { resource: Resource; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState('');
  const takeOut = useTakeOut(resource.resource_id);
  const mine = !!resource.is_mine;

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!takeOut.isPending && (mine || reason.trim())) takeOut.mutate(reason.trim(), { onSuccess: () => setOpen(false) });
  };

  return (
    <Dialog open={open} onOpenChange={next => { if (!takeOut.isPending) setOpen(next); }}>
      <DialogTrigger asChild>{children}</DialogTrigger>
      <DialogContent className="sm:max-w-[480px]">
        <DialogHeader>
          <DialogTitle>Take this resource out?</DialogTitle>
          <DialogDescription>
            {mine
              ? `Other people can't find or open it any more. ${resource.can_change && !resource.changes_at_once ? 'You can send it in again later.' : 'You can put it back later.'}`
              : "People can't find or open it any more. You can put it back later."}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="space-y-4">
          {!mine && (
            <div className="space-y-2">
              <Label htmlFor="take-out-reason">Why? The person who shared it reads this.</Label>
              <Textarea
                id="take-out-reason" value={reason} onChange={e => setReason(e.target.value)} maxLength={1000} required
                className="resize-none min-h-[80px]"
              />
            </div>
          )}
          <DialogFooter className="gap-2">
            <Button type="button" variant="outline" className="cursor-pointer" onClick={() => setOpen(false)} disabled={takeOut.isPending}>Keep it</Button>
            <Button type="submit" variant="destructive" className="gap-2 cursor-pointer" disabled={takeOut.isPending || (!mine && !reason.trim())}>
              {takeOut.isPending && <Loader2 size={16} className="animate-spin" />} Yes, take it out
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
