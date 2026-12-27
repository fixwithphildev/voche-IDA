import { useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { Loader2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Label } from '../../components/ui/label';
import { Textarea } from '../../components/ui/textarea';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type Poll, type PollAnswer } from '../../services/staffService';
import { RATINGS, STAFF_KEY } from './staffRoles';

/** My answers to one poll. They are sent once. */
export default function PollForm({ poll }: { poll: Poll }) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [answers, setAnswers] = useState<PollAnswer[]>(() => poll.questions.map(() => null));
  const set = (i: number, answer: PollAnswer) => setAnswers(all => all.map((a, x) => x === i ? answer : a));
  const send = useMutation({
    mutationFn: () => staffService.answerPoll(poll.id, answers),
    onSuccess: async () => { await queryClient.invalidateQueries({ queryKey: STAFF_KEY }); toast.success('Thank you for your answers'); },
    onError: (err) => handleError(err, 'Your answers could not be sent.'),
  });
  const missing = poll.questions.some((q, i) => q.kind !== 'text' && answers[i] === null);
  const submit = (e: FormEvent) => { e.preventDefault(); if (!missing && !send.isPending) send.mutate(); };

  return (
    <form onSubmit={submit} className="space-y-5 border-t border-[hsl(var(--border))] pt-4">
      {poll.questions.map((q, i) => {
        const id = `poll-${poll.id}-${i}`;
        if (q.kind === 'text') {
          return (
            <div key={i} className="space-y-2">
              <Label htmlFor={id} className="leading-snug break-words">{q.question}</Label>
              <Textarea id={id} value={(answers[i] as string | null) ?? ''} onChange={e => set(i, e.target.value)} maxLength={2000} rows={3} placeholder="You can leave this empty" />
            </div>
          );
        }
        // A choice counts from 0, a rating from 1
        const first = q.kind === 'rating' ? 1 : 0;
        return (
          <fieldset key={i}>
            <legend className="text-sm font-medium mb-2 break-words">{q.question}</legend>
            <div className="flex flex-wrap gap-2">
              {(q.kind === 'rating' ? RATINGS : q.choices).map((label, n) => (
                <label
                  key={label}
                  className={`rounded-2xl border px-4 py-2 text-sm cursor-pointer break-words min-w-0 transition-colors has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-primary-color ${
                    answers[i] === n + first ? 'bg-primary-color text-primary-foreground border-primary-color' : 'border-[hsl(var(--border))] hover:bg-muted/40'}`}
                >
                  <input type="radio" name={id} className="sr-only" checked={answers[i] === n + first} onChange={() => set(i, n + first)} /> {label}
                </label>
              ))}
            </div>
          </fieldset>
        );
      })}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={missing || send.isPending}>{send.isPending && <Loader2 className="animate-spin" />} Send my answers</Button>
        <p className="text-sm text-muted-foreground">You can't change them afterwards.</p>
      </div>
    </form>
  );
}
