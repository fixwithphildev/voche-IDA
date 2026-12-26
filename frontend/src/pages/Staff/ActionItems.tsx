import { useRef, useState, type FormEvent, type ReactNode } from 'react';
import { useMutation } from '@tanstack/react-query';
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
import type { WorkItem, WorkItemValues } from '../../services/staffService';
import { DecisionDialog, ToneBadge } from '../Admin/AdminParts';
import { formatDate, useDialogClasses } from '../Admin/adminUtils';
import PickOne from './PickOne';
import { dayText, TASK_STATES, today } from './staffRoles';

/** How the page saves them: the notes of a meeting, or a project. */
export interface ItemActions {
  what: 'action item' | 'task';
  add: (item: WorkItemValues & { staff_id: string }) => Promise<unknown>;
  edit: (id: string, item: WorkItemValues) => Promise<unknown>;
  remove: (id: string) => Promise<unknown>;
}

/** What has to be done, by whom and by when. With `actions` it can be changed. */
export function ItemList<Item extends WorkItem>({ items, actions, about }: { items: Item[]; actions?: ItemActions; about?: (item: Item) => ReactNode }) {
  const { handleError } = useErrorHandler();
  const [editing, setEditing] = useState<Item | null>(null);
  const [removing, setRemoving] = useState<Item | null>(null);
  const remove = useMutation({
    mutationFn: (item: Item) => actions!.remove(item.id),
    onSuccess: () => toast.success(`The ${actions!.what} is removed`),
    onError: (err) => handleError(err, `The ${actions!.what} could not be removed.`),
    onSettled: () => setRemoving(null),
  });
  return (
    <>
      <Card className="p-0 gap-0 overflow-hidden">
        <ul className="divide-y divide-[hsl(var(--border))]">
          {items.map(item => {
            const done = item.status === 'done';
            const mayChange = !!actions && !done;
            return (
              <li key={item.id} className="p-4 flex flex-wrap items-center gap-x-4 gap-y-2.5">
                <div className="flex-1 min-w-[220px] space-y-0.5">
                  <p className="font-medium break-words">{item.title}</p>
                  <p className="text-sm text-muted-foreground break-words">
                    {item.is_mine ? 'You' : item.full_name}{item.has_left && ' (has left)'} · {done ? `finished ${formatDate(item.done_at, false)}` : `due ${dayText(item.due_date)}`}
                  </p>
                  {about?.(item)}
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
      {actions && editing && <EditDialog item={editing} actions={actions} onClose={() => setEditing(null)} />}
      <DecisionDialog
        config={actions && removing ? {
          title: `Remove this ${actions.what}?`, description: `It goes from ${removing.is_mine ? 'your tasks' : `the tasks of ${removing.full_name}`} too, with everything that was written about it, and can't be brought back.`,
          confirmLabel: 'Remove', destructive: true, reason: 'none',
        } : null}
        pending={remove.isPending} onCancel={() => setRemoving(null)} onConfirm={() => remove.mutate(removing!)}
      />
    </>
  );
}

function EditDialog({ item, actions, onClose }: { item: WorkItem; actions: ItemActions; onClose: () => void }) {
  const classes = useDialogClasses();
  const { handleError } = useErrorHandler();
  const [title, setTitle] = useState(item.title);
  const [dueDate, setDueDate] = useState(item.due_date);
  const save = useMutation({
    mutationFn: () => actions.edit(item.id, { title, due_date: dueDate }),
    onSuccess: () => { toast.success(`The ${actions.what} is up to date`); onClose(); },
    onError: (err) => handleError(err, `The ${actions.what} could not be saved.`),
  });
  const missing = !title.trim() || !dueDate;
  const submit = (e: FormEvent) => { e.preventDefault(); if (!missing && !save.isPending) save.mutate(); };
  return (
    <Dialog open onOpenChange={open => { if (!open && !save.isPending) onClose(); }}>
      <DialogContent className={`sm:max-w-[480px] border shadow-xl ${classes.content}`}>
        <form onSubmit={submit} className="space-y-4">
          <DialogHeader>
            <DialogTitle>Change the {actions.what}</DialogTitle>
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
export function AddItem({ actions, people }: {
  actions: ItemActions;
  /** Who can do it. None while they load */
  people?: { staff_id: string; full_name: string; is_me: boolean }[];
}) {
  const { handleError } = useErrorHandler();
  const first = useRef<HTMLInputElement>(null);
  const [title, setTitle] = useState('');
  const [staffId, setStaffId] = useState('');
  const [dueDate, setDueDate] = useState('');
  const add = useMutation({
    mutationFn: () => actions.add({ staff_id: staffId, title, due_date: dueDate }),
    onSuccess: () => {
      const person = people?.find(p => p.staff_id === staffId);
      toast.success(person?.is_me ? 'It is on your list of tasks' : `${person?.full_name ?? 'They'} has a new task`);
      setTitle('');
      setStaffId('');
      first.current?.focus();
    },
    onError: (err) => handleError(err, `The ${actions.what} could not be added.`),
  });
  const missing = !title.trim() || !staffId || !dueDate;
  const submit = (e: FormEvent) => { e.preventDefault(); if (!missing && !add.isPending) add.mutate(); };
  return (
    <Card className="p-5">
      <form onSubmit={submit} className="space-y-4">
        <div className="space-y-2">
          <Label htmlFor="item-title">What has to be done</Label>
          <Input ref={first} id="item-title" value={title} onChange={e => setTitle(e.target.value)} maxLength={500} autoComplete="off" />
        </div>
        <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_12rem]">
          <PickOne
            id="item-person" label="Who does it" none={people ? 'Choose a person' : 'Loading…'} value={staffId} onChange={setStaffId}
            options={(people ?? []).map(p => ({ id: p.staff_id, name: p.is_me ? `${p.full_name} (me)` : p.full_name }))}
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
