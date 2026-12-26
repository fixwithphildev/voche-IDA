import { useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { Loader2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '../../components/ui/dialog';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type LeavingList, type LeavingPerson } from '../../services/staffService';
import { useDialogClasses } from '../Admin/adminUtils';
import PickOne from './PickOne';
import { dayText, STAFF_KEY, today } from './staffRoles';

/** HR says that someone leaves, leaves on another day, or stays after all. */
export default function LastDayDialog({ person, people = [], onSaved, onClose }: {
  /** Who leaves already. None: choose one of the people */
  person?: LeavingPerson; people?: LeavingList['others'];
  /** With the person if they have a checklist now */
  onSaved: (staffId?: string) => void; onClose: () => void;
}) {
  const classes = useDialogClasses();
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [staffId, setStaffId] = useState(person?.staff_id ?? '');
  const [lastDay, setLastDay] = useState(person?.last_day ?? '');
  const name = person?.full_name ?? people.find(p => p.staff_id === staffId)?.full_name ?? 'This person';
  const save = useMutation({
    mutationFn: (day: string | null) => staffService.setLastDay(staffId, day),
    onSuccess: async (list, day) => {
      const leaves = list.people.some(p => p.staff_id === staffId);
      onSaved(leaves ? staffId : undefined);
      queryClient.setQueryData<LeavingList>([...STAFF_KEY, 'leaving'], list);
      await queryClient.invalidateQueries({ queryKey: STAFF_KEY });
      toast.success(!day ? `${name} stays` : leaves ? `The last day of ${name} is ${dayText(day)}`
        : `Saved. The checklist of ${name} starts 30 days before ${dayText(day)}`);
    },
    onError: (err) => handleError(err, 'The last day could not be saved.'),
  });
  const choose = (id: string) => {
    setStaffId(id);
    setLastDay(people.find(p => p.staff_id === id)?.last_day ?? '');
  };
  const submit = (e: FormEvent) => { e.preventDefault(); if (staffId && lastDay && !save.isPending) save.mutate(lastDay); };

  return (
    <Dialog open onOpenChange={open => { if (!open && !save.isPending) onClose(); }}>
      <DialogContent className={`sm:max-w-[480px] border shadow-xl ${classes.content}`}>
        <form onSubmit={submit} className="space-y-4">
          <DialogHeader>
            <DialogTitle className="break-words pr-6">{person ? `The last day of ${person.full_name}` : 'Someone is leaving'}</DialogTitle>
            <DialogDescription className={classes.muted}>
              {person?.has_left
                ? 'With today or a later day they can sign in again, unless the IT department switched off their access.'
                : 'Their checklist starts 30 days before the last day. When that day is over, their access to the staff area ends by itself.'}
            </DialogDescription>
          </DialogHeader>
          {!person && (
            <PickOne
              id="leaving-person" label="Who" none="Choose a person" value={staffId} onChange={choose}
              options={people.map(p => ({ id: p.staff_id, name: `${p.full_name} · ${p.body_name ?? 'All bodies'}${p.is_active ? '' : ' · access is off'}` }))}
            />
          )}
          <div className="space-y-2">
            <Label htmlFor="last-day">Last day</Label>
            <Input id="last-day" type="date" value={lastDay} onChange={e => setLastDay(e.target.value)} aria-describedby="last-day-hint" />
            <p id="last-day-hint" className={`text-sm ${classes.muted}`}>
              {lastDay && lastDay < today() && !person?.has_left ? "This day is over, so they can't sign in any more once you save." : 'It is also the end date in the staff directory.'}
            </p>
          </div>
          {person && (
            <div className="rounded-lg border border-[hsl(var(--border))] p-3 flex flex-wrap items-center justify-between gap-3">
              <p className="text-sm">Not leaving after all?</p>
              <Button type="button" variant="outline" size="sm" onClick={() => save.mutate(null)} disabled={save.isPending}>They stay</Button>
            </div>
          )}
          <DialogFooter className="gap-2">
            <Button type="button" variant="ghost" onClick={onClose} disabled={save.isPending}>Cancel</Button>
            <Button type="submit" disabled={!staffId || !lastDay || lastDay === person?.last_day || save.isPending}>
              {save.isPending && <Loader2 className="animate-spin" />} Save
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
