import { useEffect, useState, type FormEvent } from 'react';
import { Button } from '../ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '../ui/dialog';
import { Label } from '../ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../ui/select';
import { Textarea } from '../ui/textarea';
import { useMuteMember, useWarnMember } from '../../hooks/useCommunitySpaces';
import type { MuteDays, SpaceMember } from '../../services/communitySpaceService';

const MUTES: { days: MuteDays; label: string }[] = [
  { days: 1, label: 'Mute for 1 day' },
  { days: 7, label: 'Mute for 7 days' },
  { days: 30, label: 'Mute for 30 days' },
];

/** What a moderator can do about a person. "" is only a choice where something else is decided too */
export type Measure = '' | 'warn' | MuteDays;

/** Warn, or mute for some time. nothing: the words for doing neither. */
export function MeasureSelect({ id, value, onChange, nothing, canWarn = true, canMute = true }: {
  id: string; value: Measure; onChange: (value: Measure) => void; nothing?: string; canWarn?: boolean; canMute?: boolean;
}) {
  return (
    <Select value={value === '' ? 'nothing' : String(value)} onValueChange={next => onChange(next === 'nothing' ? '' : next === 'warn' ? 'warn' : Number(next) as MuteDays)}>
      <SelectTrigger id={id} aria-describedby={`${id}-hint`} className="w-full sm:max-w-xs"><SelectValue /></SelectTrigger>
      <SelectContent>
        {nothing && <SelectItem value="nothing">{nothing}</SelectItem>}
        {canWarn && <SelectItem value="warn">Give a warning</SelectItem>}
        {canMute && MUTES.map(({ days, label }) => <SelectItem key={days} value={String(days)}>{label}</SelectItem>)}
      </SelectContent>
    </Select>
  );
}

export const measureHint = (measure: Measure) =>
  measure === 'warn' ? 'They get a notification with your reason, and can go on writing.'
    : measure ? 'They can read everything here, but not write until it is over.' : '';

/** Warn or mute one person in this community. */
export function WarnOrMute({ slug, member, onClose }: { slug: string; member: SpaceMember | null; onClose: () => void }) {
  const [measure, setMeasure] = useState<Measure>('warn');
  const [reason, setReason] = useState('');
  const warn = useWarnMember(slug);
  const mute = useMuteMember(slug);
  const pending = warn.isPending || mute.isPending;
  const ready = reason.trim().length >= 3;

  useEffect(() => {
    if (member) {
      setMeasure('warn');
      setReason('');
    }
  }, [member?.user_id]);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!member || !ready || pending) return;
    const person = { userId: member.user_id, reason: reason.trim() };
    if (typeof measure === 'number') mute.mutate({ ...person, days: measure }, { onSuccess: onClose });
    else warn.mutate(person, { onSuccess: onClose });
  };

  return (
    <Dialog open={!!member} onOpenChange={next => { if (!next && !pending) onClose(); }}>
      <DialogContent className="sm:max-w-[460px]">
        <DialogHeader>
          <DialogTitle className="break-words">Warn or mute {member?.display_name}</DialogTitle>
          <DialogDescription>This only counts in this community. If someone should not be on VOCHE at all, report them to the VOCHE Team.</DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="measure">What do you want to do?</Label>
            <MeasureSelect id="measure" value={measure} onChange={setMeasure} />
            <p id="measure-hint" className="text-sm text-muted-foreground" aria-live="polite">{measureHint(measure)}</p>
          </div>
          <div className="space-y-2">
            <Label htmlFor="measure-reason">Why? They read this.</Label>
            <Textarea id="measure-reason" required minLength={3} maxLength={500} value={reason} onChange={e => setReason(e.target.value)} className="min-h-[90px]" />
          </div>
          <DialogFooter className="gap-2">
            <Button type="button" variant="outline" className="cursor-pointer" onClick={onClose} disabled={pending}>Cancel</Button>
            <Button type="submit" variant="destructive" className="cursor-pointer" disabled={!ready || pending}>{measure === 'warn' ? 'Send the warning' : 'Mute'}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
