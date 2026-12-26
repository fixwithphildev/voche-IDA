import { useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { ArrowLeft, Loader2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { staffService, type StaffTask, type TaskUpdate } from '../../services/staffService';
import { ToneBadge } from '../Admin/AdminParts';
import ProgressFields, { needsReason, progressOf } from './ProgressFields';
import { problemOf, shownOnThePage } from './SignBox';
import { dayText, STAFF_KEY } from './staffRoles';

/** Going through all my open tasks at once. */
export default function CheckIn({ tasks, onDone, onReload }: { tasks: StaffTask[]; onDone: () => void; onReload: () => void }) {
  const queryClient = useQueryClient();
  const [open] = useState(tasks); // what I started with; the server says so if that changed
  const [updates, setUpdates] = useState<Record<string, TaskUpdate>>(() => Object.fromEntries(open.map(t => [t.id, progressOf(t)])));
  const send = useMutation({
    mutationFn: () => staffService.checkIn(open.map(t => ({ id: t.id, ...updates[t.id] }))),
    onSuccess: async answer => {
      queryClient.setQueryData([...STAFF_KEY, 'tasks'], answer);
      await queryClient.invalidateQueries({ queryKey: [...STAFF_KEY, 'me'] });
      const next = answer.people.filter(p => p.is_mine && p.next_checkin_on).map(p => p.next_checkin_on!).sort()[0];
      toast.success(next ? `Thank you. Your next check-in is on ${dayText(next)}` : 'Thank you. You have no open tasks now');
      onDone();
    },
    onError: shownOnThePage,
  });
  const unexplained = open.filter(t => needsReason(t, updates[t.id])).length;
  const submit = (e: FormEvent) => { e.preventDefault(); if (!unexplained && !send.isPending) send.mutate(); };
  const outdated = (send.error as { status?: number } | null)?.status === 409;

  return (
    <form onSubmit={submit} className="space-y-6 max-w-3xl">
      <Button type="button" variant="ghost" size="sm" onClick={onDone} className="-ml-2"><ArrowLeft /> All tasks</Button>
      <header className="space-y-1">
        <h2 className="text-xl font-semibold">My check-in</h2>
        <p className="text-sm text-muted-foreground">Say how each task is going. If nothing changed, leave it as it is. A short note helps your lead.</p>
      </header>
      <ol className="space-y-4">
        {open.map(t => (
          <li key={t.id}>
            <Card role="group" aria-label={t.title} className="p-5 flex flex-col gap-4">
              <div className="space-y-1">
                <p className="font-medium break-words">{t.title}</p>
                <p className="text-sm text-muted-foreground flex flex-wrap items-center gap-2">
                  Due {dayText(t.due_date)} {t.overdue && <ToneBadge tone="red">Late</ToneBadge>}
                </p>
              </div>
              <ProgressFields task={t} value={updates[t.id]} onChange={value => setUpdates(u => ({ ...u, [t.id]: value }))} />
            </Card>
          </li>
        ))}
      </ol>
      {send.error && (
        <div role="alert" className="rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-sm space-y-2">
          <p>{problemOf(send.error)[0]}</p>
          {outdated && <Button type="button" variant="outline" size="sm" onClick={onReload}>Load my tasks again</Button>}
        </div>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={!!unexplained || send.isPending}>{send.isPending && <Loader2 className="animate-spin" />} Send my check-in</Button>
        {!!unexplained && <p role="status" className="text-sm text-muted-foreground">Write what is blocking a task before you send it.</p>}
      </div>
    </form>
  );
}
