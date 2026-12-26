import { useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { Loader2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Checkbox } from '../../components/ui/checkbox';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '../../components/ui/dialog';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../../components/ui/select';
import { Textarea } from '../../components/ui/textarea';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type StaffTask, type StaffTaskWithNotes, type TaskPerson } from '../../services/staffService';
import { useDialogClasses } from '../Admin/adminUtils';
import { STAFF_KEY, today } from './staffRoles';

/** Adds a task for one of `people` (me, or someone I lead), or changes one. Of a deliverable only the date can change. */
export default function TaskDialog({ task, people = [], startWith = '', onSaved, onClose }: {
  task?: StaffTask; people?: TaskPerson[]; startWith?: string; onSaved?: (task: StaffTaskWithNotes) => void; onClose: () => void;
}) {
  const classes = useDialogClasses();
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [staffId, setStaffId] = useState(startWith);
  const [title, setTitle] = useState(task?.title ?? '');
  const [details, setDetails] = useState(task?.details ?? '');
  const [dueDate, setDueDate] = useState(task?.due_date ?? '');
  const [shared, setShared] = useState(task?.shared ?? false);
  const isDeliverable = task?.kind === 'deliverable';
  const person = people.find(p => p.staff_id === staffId);
  const mine = task ? task.is_mine : person?.is_mine;
  const missing = !title.trim() || !dueDate || (!task && !person);

  const save = useMutation({
    mutationFn: () => !task ? staffService.addTask({ staff_id: staffId, title, details, due_date: dueDate, shared })
      : staffService.editTask(task.id, isDeliverable ? { due_date: dueDate } : { title, details, due_date: dueDate, shared }),
    onSuccess: async saved => {
      await queryClient.invalidateQueries({ queryKey: STAFF_KEY });
      toast.success(task ? 'The task is up to date' : saved.is_mine ? 'The task is added' : `${saved.full_name} has a new task`);
      onSaved?.(saved);
      onClose();
    },
    onError: (err) => handleError(err, 'The task could not be saved.'),
  });
  const submit = (e: FormEvent) => { e.preventDefault(); if (!missing && !save.isPending) save.mutate(); };

  return (
    <Dialog open onOpenChange={open => { if (!open && !save.isPending) onClose(); }}>
      <DialogContent className={`sm:max-w-[520px] max-h-[90vh] overflow-y-auto border shadow-xl ${classes.content}`}>
        <form onSubmit={submit} className="space-y-4">
          <DialogHeader>
            <DialogTitle>{isDeliverable ? 'Change the due date' : task ? 'Change the task' : 'Add a task'}</DialogTitle>
            <DialogDescription className={classes.muted}>
              {isDeliverable ? 'The rest is part of the signed agreement, so it stays as it is.'
                : mine ? 'You say yourself when it is done, and nobody has to confirm it. Your lead, HR and management can see it.'
                : task?.kind === 'meeting' ? 'It is an action item of a meeting, so it changes in the notes too. They say themselves when it is done.'
                : task?.kind === 'project' ? 'It is a task of a project, so it changes there too. They say themselves when it is done.'
                : 'They say how it is going, and you confirm it when it is done.'}
            </DialogDescription>
          </DialogHeader>

          {!task && people.length > 1 && (
            <div className="space-y-2">
              <Label htmlFor="task-person">For</Label>
              <Select value={staffId} onValueChange={setStaffId}>
                <SelectTrigger id="task-person" className="w-full"><SelectValue placeholder="Choose a person" /></SelectTrigger>
                <SelectContent className={classes.menu}>
                  {people.map(p => (
                    <SelectItem key={p.staff_id} value={p.staff_id} className={`cursor-pointer ${classes.option}`}>
                      {p.is_mine ? 'Me' : p.full_name}{p.is_mine && people.filter(x => x.is_mine).length > 1 && ` at ${p.body_name ?? 'all bodies'}`}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          )}
          {!isDeliverable && (
            <>
              <div className="space-y-2">
                <Label htmlFor="task-title">What has to be done</Label>
                <Input id="task-title" value={title} onChange={e => setTitle(e.target.value)} maxLength={500} required autoComplete="off" />
              </div>
              <div className="space-y-2">
                <Label htmlFor="task-details">Details <span className={`font-normal ${classes.muted}`}>(optional)</span></Label>
                <Textarea id="task-details" value={details} onChange={e => setDetails(e.target.value)} maxLength={2000} rows={3} />
              </div>
            </>
          )}
          <div className="space-y-2">
            <Label htmlFor="task-date">Due date</Label>
            <Input id="task-date" type="date" min={task && task.due_date < today() ? undefined : today()} value={dueDate} onChange={e => setDueDate(e.target.value)} required className="w-full sm:w-48" />
          </div>
          {!isDeliverable && (
            <label className="flex items-start gap-2.5 text-sm cursor-pointer py-1">
              <Checkbox checked={shared} onCheckedChange={on => setShared(on === true)} className="mt-0.5" />
              <span>
                Show it to {mine ? 'my' : 'their'} team
                <span className={`block ${classes.muted}`}>
                  {mine ? 'Your department, and the people with the same lead, can read it and leave a comment.' : 'Their department, and the people with the same lead, can read it and leave a comment.'}
                </span>
              </span>
            </label>
          )}

          <DialogFooter className="gap-2">
            <Button type="button" variant="ghost" onClick={onClose} disabled={save.isPending}>Cancel</Button>
            <Button type="submit" disabled={missing || save.isPending}>
              {save.isPending && <Loader2 className="animate-spin" />} {task ? 'Save' : 'Add'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
