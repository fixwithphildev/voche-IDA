import { useRef, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { toast } from 'sonner';
import { ListChecks, Loader2, Pencil, Plus, Trash2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '../../components/ui/dialog';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type ActionItem, type Meeting } from '../../services/staffService';
import { DecisionDialog, ToneBadge } from '../Admin/AdminParts';
import { formatDate, useDialogClasses } from '../Admin/adminUtils';
import PickOne from './PickOne';
import { dayText, STAFF_KEY, TASK_STATES, today } from './staffRoles';

/** After a change of the notes: they are up to date, and the lists that show them load again. */
function useSavedNotes() {
  const queryClient = useQueryClient();
  return (saved: Meeting) => {
    queryClient.setQueryData([...STAFF_KEY, 'meeting', saved.id], saved);
    for (const list of ['meetings', 'tasks', 'calendar', 'me']) queryClient.invalidateQueries({ queryKey: [...STAFF_KEY, list] });
  };
}

/** What has to be done, by whom and by when. With `notes` they can be changed, for those who can change the notes. */
export function ItemList({ items, notes, withMeeting }: { items: ActionItem[]; notes?: Meeting; withMeeting?: boolean }) {
  const { handleError } = useErrorHandler();
  const saved = useSavedNotes();
  const [editing, setEditing] = useState<ActionItem | null>(null);
  const [removing, setRemoving] = useState<ActionItem | null>(null);
  const remove = useMutation({
    mutationFn: (item: ActionItem) => staffService.removeActionItem(item.meeting_id, item.id),
    onSuccess: result => { saved(result); toast.success('The action item is removed'); },
    onError: (err) => handleError(err, 'The action item could not be removed.'),
    onSettled: () => setRemoving(null),
  });
  return (
    <>
      <Card className="p-0 gap-0 overflow-hidden">
        <ul className="divide-y divide-[hsl(var(--border))]">
          {items.map(item => {
            const done = item.status === 'done';
            const mayChange = notes?.can_edit && !done;
            return (
              <li key={item.id} className="p-4 flex flex-wrap items-center gap-x-4 gap-y-2.5">
                <div className="flex-1 min-w-[220px] space-y-0.5">
                  <p className="font-medium break-words">{item.title}</p>
                  <p className="text-sm text-muted-foreground break-words">
                    {item.is_mine ? 'You' : item.full_name}{item.has_left && ' (has left)'} · {done ? `finished ${formatDate(item.done_at, false)}` : `due ${dayText(item.due_date)}`}
                  </p>
                  {withMeeting && (
                    <p className="text-sm break-words">
                      <Link to={`/staff?tab=meetings&meeting=${item.meeting_id}`} className="text-primary hover:underline">{item.meeting_title}, {dayText(item.meeting_on)}</Link>
                    </p>
                  )}
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <ToneBadge tone={TASK_STATES[item.status].tone}>{TASK_STATES[item.status].label}</ToneBadge>
                  {item.overdue && <ToneBadge tone="red">Late</ToneBadge>}
                </div>
                <div className="flex flex-wrap gap-2 empty:hidden">
                  {item.can_open && (
                    <Button asChild size="sm" variant="outline">
                      <Link to={`/staff?tab=tasks&task=${item.id}`} aria-label={`${item.is_mine && !done ? 'Update' : 'Open'} the task: ${item.title}`}><ListChecks /> {item.is_mine && !done ? 'Update' : 'Open'}</Link>
                    </Button>
                  )}
                  {mayChange && <Button size="sm" variant="outline" onClick={() => setEditing(item)} aria-label={`Change: ${item.title}`} title="Change"><Pencil /></Button>}
                  {mayChange && <Button size="sm" variant="outline" onClick={() => setRemoving(item)} aria-label={`Remove: ${item.title}`} title="Remove"><Trash2 /></Button>}
                </div>
              </li>
            );
          })}
        </ul>
      </Card>
      {editing && <EditDialog item={editing} onClose={() => setEditing(null)} />}
      <DecisionDialog
        config={removing ? {
          title: 'Remove this action item?', description: `It goes from ${removing.is_mine ? 'your tasks' : `the tasks of ${removing.full_name}`} too, with everything that was written about it, and can't be brought back.`,
          confirmLabel: 'Remove', destructive: true, reason: 'none',
        } : null}
        pending={remove.isPending} onCancel={() => setRemoving(null)} onConfirm={() => remove.mutate(removing!)}
      />
    </>
  );
}

function EditDialog({ item, onClose }: { item: ActionItem; onClose: () => void }) {
  const classes = useDialogClasses();
  const { handleError } = useErrorHandler();
  const saved = useSavedNotes();
  const [title, setTitle] = useState(item.title);
  const [dueDate, setDueDate] = useState(item.due_date);
  const save = useMutation({
    mutationFn: () => staffService.editActionItem(item.meeting_id, item.id, { title, due_date: dueDate }),
    onSuccess: result => { saved(result); toast.success('The action item is up to date'); onClose(); },
    onError: (err) => handleError(err, 'The action item could not be saved.'),
  });
  const missing = !title.trim() || !dueDate;
  const submit = (e: FormEvent) => { e.preventDefault(); if (!missing && !save.isPending) save.mutate(); };
  return (
    <Dialog open onOpenChange={open => { if (!open && !save.isPending) onClose(); }}>
      <DialogContent className={`sm:max-w-[480px] border shadow-xl ${classes.content}`}>
        <form onSubmit={submit} className="space-y-4">
          <DialogHeader>
            <DialogTitle>Change the action item</DialogTitle>
            <DialogDescription className={classes.muted}>To give it to someone else, remove it and add it again.</DialogDescription>
          </DialogHeader>
          <div className="space-y-2">
            <Label htmlFor="item-edit-title">What has to be done</Label>
            <Input id="item-edit-title" value={title} onChange={e => setTitle(e.target.value)} maxLength={500} required autoComplete="off" />
          </div>
          <div className="space-y-2">
            <Label htmlFor="item-edit-date">By when</Label>
            <Input id="item-edit-date" type="date" min={item.due_date < today() ? undefined : today()} value={dueDate} onChange={e => setDueDate(e.target.value)} required className="w-full sm:w-48" />
          </div>
          <DialogFooter className="gap-2">
            <Button type="button" variant="ghost" onClick={onClose} disabled={save.isPending}>Cancel</Button>
            <Button type="submit" disabled={missing || save.isPending}>{save.isPending && <Loader2 className="animate-spin" />} Save</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** One after the other: the form is empty again after each, and only keeps the date. */
export function AddItem({ notes }: { notes: Meeting }) {
  const { handleError } = useErrorHandler();
  const saved = useSavedNotes();
  const first = useRef<HTMLInputElement>(null);
  const [title, setTitle] = useState('');
  const [staffId, setStaffId] = useState('');
  const [dueDate, setDueDate] = useState('');
  const people = useQuery({
    queryKey: [...STAFF_KEY, 'meeting-people', notes.org_id ?? '', notes.department_id ?? ''], queryFn: () => staffService.meetingPeople(notes),
  });
  const add = useMutation({
    mutationFn: () => staffService.addActionItem(notes.id, { staff_id: staffId, title, due_date: dueDate }),
    onSuccess: result => {
      saved(result);
      const person = people.data?.find(p => p.staff_id === staffId);
      toast.success(person?.is_me ? 'It is on your list of tasks' : `${person?.full_name ?? 'They'} has a new task`);
      setTitle('');
      setStaffId('');
      first.current?.focus();
    },
    onError: (err) => handleError(err, 'The action item could not be added.'),
  });
  const missing = !title.trim() || !staffId || !dueDate;
  const submit = (e: FormEvent) => { e.preventDefault(); if (!missing && !add.isPending) add.mutate(); };
  const there = new Set(notes.people.map(p => p.staff_id));
  // Those who were there first
  const choices = [...(people.data ?? [])].sort((a, b) => Number(there.has(b.staff_id)) - Number(there.has(a.staff_id)));
  return (
    <Card className="p-5">
      <form onSubmit={submit} className="space-y-4">
        <div className="space-y-2">
          <Label htmlFor="item-title">What has to be done</Label>
          <Input ref={first} id="item-title" value={title} onChange={e => setTitle(e.target.value)} maxLength={500} autoComplete="off" />
        </div>
        <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_12rem]">
          <PickOne
            id="item-person" label="Who does it" none={people.isLoading ? 'Loading…' : 'Choose a person'} value={staffId} onChange={setStaffId}
            options={choices.map(p => ({ id: p.staff_id, name: p.is_me ? `${p.full_name} (me)` : p.full_name }))}
          />
          <div className="space-y-2">
            <Label htmlFor="item-date">By when</Label>
            <Input id="item-date" type="date" min={today()} value={dueDate} onChange={e => setDueDate(e.target.value)} />
          </div>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm text-muted-foreground">It goes to their list of tasks. They say themselves when it is done.</p>
          <Button type="submit" disabled={missing || add.isPending} className="w-full sm:w-auto">{add.isPending ? <Loader2 className="animate-spin" /> : <Plus />} Add</Button>
        </div>
      </form>
    </Card>
  );
}
