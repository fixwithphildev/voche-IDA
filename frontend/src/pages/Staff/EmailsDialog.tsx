import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { Loader2, Send } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Checkbox } from '../../components/ui/checkbox';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '../../components/ui/dialog';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type EmailChoice, type EmailTopic, type StaffMe } from '../../services/staffService';
import { useDialogClasses } from '../Admin/adminUtils';
import { STAFF_KEY } from './staffRoles';

const OFTEN: { id: EmailChoice['how_often']; label: string; hint: string }[] = [
  { id: 'daily', label: 'On working days', hint: 'In the morning, one email at most.' },
  { id: 'weekly', label: 'On Mondays', hint: 'One email for the whole week.' },
  { id: 'never', label: 'Never', hint: 'You see it only when you open the staff area.' },
];
const TOPICS: { id: EmailTopic; label: string; hint: string }[] = [
  { id: 'tasks', label: 'Tasks and check-ins', hint: 'What is late or due soon, what you have to confirm, and the deadlines of your calls and projects.' },
  { id: 'lists', label: 'Agreements, polls, onboarding and leaving', hint: 'What waits for you to sign, answer or tick.' },
  { id: 'calendar', label: 'Calendar', hint: 'Meetings, deadlines, events and days off.' },
  { id: 'news', label: 'News', hint: 'The titles of new posts.' },
];

/** Which emails I get. The IT department can also try out the sending. */
export default function EmailsDialog({ me, onClose }: { me: StaffMe; onClose: () => void }) {
  const classes = useDialogClasses();
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const emails = useQuery({ queryKey: [...STAFF_KEY, 'emails'], queryFn: staffService.emails });
  const [changed, setChanged] = useState<Partial<EmailChoice>>({});
  const howOften = changed.how_often ?? emails.data?.how_often ?? 'daily';
  const topics = changed.topics ?? emails.data?.topics ?? [];

  const save = useMutation({
    mutationFn: () => staffService.chooseEmails({ how_often: howOften, topics }),
    onSuccess: (saved) => {
      queryClient.setQueryData([...STAFF_KEY, 'emails'], saved);
      toast.success(saved.how_often === 'never' ? 'You get no emails about the staff area' : 'Your choice is saved');
      onClose();
    },
    onError: (err) => handleError(err, 'Your choice could not be saved.'),
  });
  const test = useMutation({ mutationFn: staffService.sendTestEmail, onError: () => {} });  // said below the button, and not in a toast

  return (
    <Dialog open onOpenChange={open => { if (!open && !save.isPending) onClose(); }}>
      <DialogContent className={`sm:max-w-[520px] max-h-[90vh] overflow-y-auto border shadow-xl ${classes.content}`}>
        <DialogHeader>
          <DialogTitle>My emails</DialogTitle>
          <DialogDescription className={classes.muted}>
            {me.staff_login
              ? 'One email with everything that waits for you, and only when there is something new.'
              : 'Only people with a staff login get the morning email. You can test the sending here.'}
          </DialogDescription>
        </DialogHeader>

        {emails.isLoading && <Loader2 className="animate-spin text-primary-color mx-auto my-8" size={28} aria-label="Loading" />}
        {emails.isError && (
          <p className="text-sm" role="alert">
            Your emails could not load. <button type="button" className="underline cursor-pointer" onClick={() => emails.refetch()}>Try again</button>
          </p>
        )}
        {emails.data && (
          <div className="space-y-5">
            {!emails.data.sending && !me.superadmin && (
              <p className="rounded-lg border border-[hsl(var(--border))] bg-muted/40 p-3 text-sm">
                VOCHE can't send you emails yet. Your choice is kept for when it can.
              </p>
            )}
            {me.staff_login && (
              <>
                <fieldset className="space-y-2">
                  <legend className="text-sm font-medium mb-2">When</legend>
                  {OFTEN.map(o => (
                    <label
                      key={o.id}
                      className={`flex items-start gap-3 rounded-lg border p-3 text-sm cursor-pointer has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring ${
                        howOften === o.id ? 'border-primary-color bg-primary-color/10' : 'border-[hsl(var(--border))]'}`}
                    >
                      <input
                        type="radio" name="emails-often" value={o.id} checked={howOften === o.id}
                        onChange={() => setChanged(c => ({ ...c, how_often: o.id }))} className="mt-0.5 h-4 w-4 shrink-0 accent-[hsl(var(--primary))]"
                      />
                      <span><span className="font-medium">{o.label}</span><span className={`block ${classes.muted}`}>{o.hint}</span></span>
                    </label>
                  ))}
                </fieldset>
                {howOften !== 'never' && (
                  <fieldset className="space-y-3">
                    <legend className="text-sm font-medium mb-2">About</legend>
                    {TOPICS.map(t => (
                      <label key={t.id} className="flex items-start gap-3 text-sm cursor-pointer">
                        <Checkbox
                          checked={topics.includes(t.id)} className="mt-0.5"
                          onCheckedChange={on => setChanged(c => ({
                            ...c, topics: TOPICS.map(x => x.id).filter(id => (id === t.id ? on === true : topics.includes(id))),
                          }))}
                        />
                        <span>{t.label}<span className={`block ${classes.muted}`}>{t.hint}</span></span>
                      </label>
                    ))}
                    {!topics.length && <p className={`text-sm ${classes.muted}`} role="status">With nothing chosen, you get no emails.</p>}
                  </fieldset>
                )}
              </>
            )}
            {me.superadmin && (
              <section className="rounded-lg border border-[hsl(var(--border))] p-3 space-y-3 text-sm">
                <p className="break-words">
                  <span className="font-medium">For the IT department.</span>{' '}
                  {emails.data.sending ? `VOCHE can send emails to ${me.email}. Send yourself one to see if it arrives.` : emails.data.why_not}
                </p>
                <Button type="button" variant="outline" size="sm" onClick={() => test.mutate()} disabled={!emails.data.sending || test.isPending}>
                  {test.isPending ? <Loader2 className="animate-spin" /> : <Send />} Send me a test email
                </Button>
                <p role="status" className="break-words empty:hidden">
                  {test.isSuccess && 'It is on its way. Look in your spam folder too.'}
                  {test.isError && ((test.error as { message?: string }).message || 'It could not be sent.')}
                </p>
              </section>
            )}
          </div>
        )}

        <DialogFooter className="gap-2">
          <Button type="button" variant="ghost" onClick={onClose} disabled={save.isPending}>{me.staff_login ? 'Cancel' : 'Close'}</Button>
          {me.staff_login && (
            <Button type="button" onClick={() => save.mutate()} disabled={!emails.data || save.isPending}>
              {save.isPending && <Loader2 className="animate-spin" />} Save
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
