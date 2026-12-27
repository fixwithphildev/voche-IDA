import { useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { CircleDot, Loader2, MessageSquareText, Plus, Star, Trash2, type LucideIcon } from 'lucide-react';
import { Button } from '../../components/ui/button';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '../../components/ui/dialog';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { Textarea } from '../../components/ui/textarea';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type NewsAudience, type PollQuestion, type QuestionKind } from '../../services/staffService';
import { useDialogClasses } from '../Admin/adminUtils';
import KindPicker from './KindPicker';
import PickOne from './PickOne';
import { audienceChoices, audienceKey, RATINGS, STAFF_KEY, today } from './staffRoles';

const MOST_QUESTIONS = 10;
const MOST_CHOICES = 10;
const QUESTION_KINDS: Record<QuestionKind, { label: string; icon: LucideIcon; hint: string }> = {
  rating: { label: 'Rating', icon: Star, hint: `Five answers: ${RATINGS.join(', ')}.` },
  choice: { label: 'Choice', icon: CircleDot, hint: 'One of the answers that you write.' },
  text: { label: 'Own words', icon: MessageSquareText, hint: 'People can leave this one empty.' },
};
const inAWeek = () => new Date(Date.now() + 7 * 86_400_000).toLocaleDateString('en-CA');
const newQuestion = (): PollQuestion => ({ kind: 'rating', question: '', choices: ['', ''] });
const isWritten = (q: PollQuestion) => !!q.question.trim() && (q.kind !== 'choice' || q.choices.filter(c => c.trim()).length >= 2);

/** Write a poll. Once it is out, the questions can't be changed. */
export default function PollDialog({ audiences, onClose }: { audiences: NewsAudience[]; onClose: () => void }) {
  const classes = useDialogClasses();
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [askedKey, setAskedKey] = useState('');
  const [title, setTitle] = useState('');
  const [text, setText] = useState('');
  const [anonymous, setAnonymous] = useState(true);
  const [closesOn, setClosesOn] = useState(inAWeek);
  const [questions, setQuestions] = useState([newQuestion()]);
  const audience = audiences.find(a => audienceKey(a) === askedKey);
  const change = (i: number, changes: Partial<PollQuestion>) => setQuestions(all => all.map((q, x) => x === i ? { ...q, ...changes } : q));

  const start = useMutation({
    mutationFn: () => staffService.startPoll({
      title, text, anonymous, closes_on: closesOn, questions, org_id: audience?.org_id ?? null, department_id: audience?.department_id ?? null,
    }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: STAFF_KEY });
      toast.success('The poll is out');
      onClose();
    },
    onError: (err) => handleError(err, 'The poll could not be started.'),
  });
  const missing = !audience || !title.trim() || !closesOn || !questions.every(isWritten);
  const submit = (e: FormEvent) => { e.preventDefault(); if (!missing && !start.isPending) start.mutate(); };

  return (
    <Dialog open onOpenChange={open => { if (!open && !start.isPending) onClose(); }}>
      <DialogContent className={`sm:max-w-[640px] max-h-[90vh] overflow-y-auto border shadow-xl ${classes.content}`}>
        <form onSubmit={submit} className="space-y-5">
          <DialogHeader>
            <DialogTitle>Start a poll</DialogTitle>
            <DialogDescription className={classes.muted}>Keep it short. Once it is out, the questions can't be changed.</DialogDescription>
          </DialogHeader>
          <div className="space-y-2">
            <Label htmlFor="poll-title">Title</Label>
            <Input id="poll-title" value={title} onChange={e => setTitle(e.target.value)} maxLength={200} required autoComplete="off" placeholder="How are we doing this month?" />
          </div>
          <div className="space-y-2">
            <Label htmlFor="poll-text">Why you ask <span className={`font-normal ${classes.muted}`}>(optional)</span></Label>
            <Textarea id="poll-text" value={text} onChange={e => setText(e.target.value)} maxLength={2000} rows={2} />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="min-w-0"><PickOne id="poll-audience" label="Who is asked" none="Choose" value={askedKey} onChange={setAskedKey} options={audienceChoices(audiences)} /></div>
            <div className="space-y-2 min-w-0">
              <Label htmlFor="poll-closes">Last day to answer</Label>
              <Input id="poll-closes" type="date" value={closesOn} min={today()} max="2100-12-31" onChange={e => setClosesOn(e.target.value)} required />
            </div>
          </div>
          <fieldset className="space-y-2">
            <legend className="text-sm font-medium mb-2">Names</legend>
            {[
              { value: true, label: 'Anonymous', hint: 'Nobody sees who wrote what. The results show once the poll is closed, if at least 5 people have answered.' },
              { value: false, label: 'With names', hint: 'HR and management see who answered what, from the first answer on.' },
            ].map(o => (
              <label key={o.label} className="flex items-start gap-2.5 text-sm cursor-pointer py-1">
                <input type="radio" name="poll-names" checked={anonymous === o.value} onChange={() => setAnonymous(o.value)} className="mt-1 accent-[#0066cc]" />
                <span>{o.label}<span className={`block ${classes.muted}`}>{o.hint}</span></span>
              </label>
            ))}
          </fieldset>

          {questions.map((q, i) => (
            <fieldset key={i} className="rounded-lg border border-[hsl(var(--border))] px-4 pb-4 space-y-4">
              <legend className="text-sm font-semibold px-1">Question {i + 1}</legend>
              <div className="flex gap-2">
                <Input
                  aria-label={`Question ${i + 1}`} value={q.question} onChange={e => change(i, { question: e.target.value })} maxLength={500} required autoComplete="off"
                  placeholder={i === 0 ? 'How was your month?' : undefined}
                />
                {questions.length > 1 && (
                  <Button type="button" variant="outline" size="icon" aria-label={`Remove question ${i + 1}`} title="Remove" onClick={() => setQuestions(questions.filter((_, x) => x !== i))}><Trash2 /></Button>
                )}
              </div>
              <div className="space-y-2">
                <KindPicker name={`poll-kind-${i}`} legend="Answer" kinds={Object.keys(QUESTION_KINDS) as QuestionKind[]} about={QUESTION_KINDS} kind={q.kind} onChange={kind => change(i, { kind })} />
                <p className={`text-sm ${classes.muted}`}>{QUESTION_KINDS[q.kind].hint}</p>
              </div>
              {q.kind === 'choice' && (
                <div className="space-y-2">
                  {q.choices.map((c, n) => (
                    <div key={n} className="flex gap-2">
                      <Input
                        aria-label={`Answer ${n + 1} to question ${i + 1}`} value={c} maxLength={200} autoComplete="off" placeholder={`Answer ${n + 1}`}
                        onChange={e => change(i, { choices: q.choices.map((old, x) => x === n ? e.target.value : old) })}
                      />
                      {q.choices.length > 2 && (
                        <Button type="button" variant="ghost" size="icon" aria-label={`Remove answer ${n + 1}`} title="Remove" onClick={() => change(i, { choices: q.choices.filter((_, x) => x !== n) })}><Trash2 /></Button>
                      )}
                    </div>
                  ))}
                  {q.choices.length < MOST_CHOICES && (
                    <Button type="button" variant="outline" size="sm" onClick={() => change(i, { choices: [...q.choices, ''] })}><Plus /> Add an answer</Button>
                  )}
                </div>
              )}
            </fieldset>
          ))}
          {questions.length < MOST_QUESTIONS && (
            <Button type="button" variant="outline" size="sm" onClick={() => setQuestions([...questions, newQuestion()])}><Plus /> Add a question</Button>
          )}

          <DialogFooter className="gap-2">
            <Button type="button" variant="ghost" onClick={onClose} disabled={start.isPending}>Cancel</Button>
            <Button type="submit" disabled={missing || start.isPending}>{start.isPending && <Loader2 className="animate-spin" />} Start the poll</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
