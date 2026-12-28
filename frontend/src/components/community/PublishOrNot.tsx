import { useState } from 'react';
import { Button } from '../ui/button';
import { Label } from '../ui/label';
import { Textarea } from '../ui/textarea';

/** The two answers to something that waits for approval. "No" asks why first: the writer reads it. */
export function PublishOrNot({ id, title, reasonNeeded = false, pending, onDecide }: {
  id: string; title: string; reasonNeeded?: boolean; pending: boolean; onDecide: (publish: boolean, reason: string) => void;
}) {
  const [refusing, setRefusing] = useState(false);
  const [reason, setReason] = useState('');
  if (!refusing) {
    return (
      <div className="flex flex-wrap gap-2">
        <Button size="sm" className="cursor-pointer" disabled={pending} onClick={() => onDecide(true, '')} aria-label={`Publish ${title}`}>Publish</Button>
        <Button size="sm" variant="outline" className="cursor-pointer" disabled={pending} onClick={() => setRefusing(true)} aria-label={`Do not publish ${title}`}>Do not publish</Button>
      </div>
    );
  }
  return (
    <div className="space-y-3">
      <div className="space-y-2">
        <Label htmlFor={`reason-${id}`}>Why not? The member reads this.{reasonNeeded ? '' : ' (you can leave it empty)'}</Label>
        <Textarea id={`reason-${id}`} value={reason} onChange={e => setReason(e.target.value)} maxLength={500} className="min-h-[70px] resize-none" autoFocus />
      </div>
      <div className="flex flex-wrap gap-2">
        <Button size="sm" variant="destructive" className="cursor-pointer" disabled={pending || (reasonNeeded && !reason.trim())} onClick={() => onDecide(false, reason.trim())}>Do not publish</Button>
        <Button size="sm" variant="outline" className="cursor-pointer" disabled={pending} onClick={() => setRefusing(false)}>Back</Button>
      </div>
    </div>
  );
}
