import { useQuery } from '@tanstack/react-query';
import { Loader2 } from 'lucide-react';
import { staffService, type Poll, type PollResults as Results } from '../../services/staffService';
import { RATINGS, STAFF_KEY } from './staffRoles';

/** What people answered, for HR and management. The server says when an anonymous poll shows nothing yet. */
export default function PollResults({ poll }: { poll: Poll }) {
  const results = useQuery({ queryKey: [...STAFF_KEY, 'polls', poll.id, 'results', poll.people_answered, poll.closed], queryFn: () => staffService.pollResults(poll.id), staleTime: 0 });
  const box = 'border-t border-[hsl(var(--border))] pt-4';
  if (results.isLoading) return <div className={box} aria-busy="true"><Loader2 className="animate-spin text-primary-color" size={20} /></div>;
  if (!results.data) return <p className={`${box} text-sm text-muted-foreground`}>Could not load the results. Check your connection and try again.</p>;
  if (results.data.hidden) {
    return (
      <p className={`${box} text-sm text-muted-foreground`}>
        {results.data.hidden === 'open' ? 'This poll is anonymous, so the results show once it is closed.'
          : 'Fewer than 5 people have answered. The answers stay hidden, or it would be easy to guess who wrote what.'}
      </p>
    );
  }
  return <ol className={`${box} space-y-6`}>{results.data.questions.map((q, i) => <li key={i}><Question question={q} /></li>)}</ol>;
}

function Question({ question: q }: { question: Results['questions'][number] }) {
  const labels = q.kind === 'rating' ? RATINGS : q.choices;
  return (
    <div className="space-y-3">
      <h3 className="font-medium break-words">
        {q.question}
        {typeof q.average === 'number' && <span className="font-normal text-muted-foreground"> · {q.average} of 5 on average</span>}
      </h3>
      {q.answered === 0 ? <p className="text-sm text-muted-foreground">No answers{q.kind !== 'text' && ' yet'}</p> : q.kind === 'text' ? (
        <ul className="space-y-2">
          {q.texts.map((t, i) => (
            <li key={i} className="rounded-lg bg-muted/40 px-3 py-2 text-sm">
              <p className="break-words whitespace-pre-line">{t.text}</p>
              {t.full_name && <p className="text-muted-foreground mt-1">{t.full_name}</p>}
            </li>
          ))}
        </ul>
      ) : (
        <ul className="space-y-2.5">
          {labels.map((label, i) => {
            const { count, names } = q.counts[i];
            const part = Math.round(100 * count / q.answered);
            return (
              <li key={label} className="text-sm">
                <div className="flex justify-between gap-3">
                  <span className="min-w-0 break-words">{label}</span>
                  <span className="shrink-0 text-muted-foreground tabular-nums">{count} ({part}%)</span>
                </div>
                <div className="mt-1 h-2 rounded bg-muted" aria-hidden><div className="h-2 rounded bg-primary-color" style={{ width: `${part}%` }} /></div>
                {names.length > 0 && <p className="mt-1 text-muted-foreground break-words">{names.join(', ')}</p>}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
