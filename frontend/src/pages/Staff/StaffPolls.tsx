import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { AlertTriangle, ChartNoAxesColumn, CircleCheck, EyeOff, Lock, Plus, Trash2, UserRound, Vote } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type Poll, type StaffMe } from '../../services/staffService';
import { DecisionDialog, EmptyState, LoadingCards, ToneBadge } from '../Admin/AdminParts';
import PollDialog from './PollDialog';
import PollForm from './PollForm';
import PollResults from './PollResults';
import { dayText, daysLeft, newsFor, STAFF_KEY } from './staffRoles';

/** Short polls. HR and management write them and see the results, the others answer the ones that ask them. */
export default function StaffPolls({ me }: { me: StaffMe }) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [writing, setWriting] = useState(false);
  const [asking, setAsking] = useState<{ poll: Poll; what: 'close' | 'remove' } | null>(null);
  const polls = useQuery({ queryKey: [...STAFF_KEY, 'polls'], queryFn: staffService.polls, staleTime: 0 });
  const act = useMutation({
    mutationFn: async ({ poll, what }: { poll: Poll; what: 'close' | 'remove' }) => { await (what === 'close' ? staffService.closePoll(poll.id) : staffService.removePoll(poll.id)); },
    onSuccess: async (_, { what }) => {
      await queryClient.invalidateQueries({ queryKey: STAFF_KEY });
      toast.success(what === 'close' ? 'The poll is closed' : 'The poll is removed');
    },
    onError: (err) => handleError(err, 'The poll could not be changed.'),
    onSettled: () => setAsking(null),
  });

  if (polls.isLoading) return <LoadingCards />;
  if (!polls.data) return <EmptyState icon={<AlertTriangle size={22} />} title="Could not load the polls" text="Check your connection and try again." />;

  const { can_make, audiences } = polls.data;
  return (
    <section className="space-y-5 max-w-3xl">
      {can_make && <div className="flex sm:justify-end"><Button className="w-full sm:w-auto" onClick={() => setWriting(true)}><Plus /> Start a poll</Button></div>}
      {polls.data.polls.length === 0 ? (
        <EmptyState
          icon={<Vote size={22} />} title={can_make ? 'No polls yet' : 'No open polls'}
          text={can_make ? 'Ask everyone, a body or a department a few short questions.' : 'When HR or management asks you something, it is here.'}
        />
      ) : (
        <ul className="space-y-4">
          {polls.data.polls.map(p => (
            <li key={p.id}><PollCard poll={p} severalBodies={me.bodies.length > 1} canManage={can_make} onAsk={what => setAsking({ poll: p, what })} /></li>
          ))}
        </ul>
      )}

      {writing && <PollDialog audiences={audiences} onClose={() => setWriting(false)} />}
      <DecisionDialog
        config={asking && (asking.what === 'close' ? {
          title: 'Close this poll now?', description: `Nobody can answer “${asking.poll.title}” any more, and it can't be opened again.`, confirmLabel: 'Close it', reason: 'none',
        } : {
          title: 'Remove this poll?', description: `“${asking.poll.title}” and all its answers are gone, and they can't be brought back.`, confirmLabel: 'Remove', destructive: true, reason: 'none',
        })}
        pending={act.isPending} onCancel={() => setAsking(null)} onConfirm={() => { if (asking) act.mutate(asking); }}
      />
    </section>
  );
}

function PollCard({ poll: p, severalBodies, canManage, onAsk }: {
  poll: Poll; severalBodies: boolean; canManage: boolean; onAsk: (what: 'close' | 'remove') => void;
}) {
  const [open, setOpen] = useState<'form' | 'results' | null>(null);
  const left = daysLeft(p.closes_on);
  const count = p.questions.length;
  return (
    <Card className="p-5 space-y-4">
      <div className="space-y-1.5">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="font-semibold text-lg leading-snug break-words min-w-0">{p.title}</h2>
          {p.closed ? <ToneBadge tone="gray"><Lock size={12} aria-hidden /> Closed</ToneBadge> : <ToneBadge tone={left.tone}>Last day: {left.text.toLowerCase()}</ToneBadge>}
          {p.answered && <ToneBadge tone="green"><CircleCheck size={12} aria-hidden /> You have answered</ToneBadge>}
        </div>
        <p className="text-sm text-muted-foreground break-words">
          {count} {count === 1 ? 'question' : 'questions'} for {newsFor(p, severalBodies)}{p.author_name && ` · from ${p.author_name}`}{!p.closed && ` · open until ${dayText(p.closes_on)}`}
        </p>
        {canManage && <p className="text-sm">{p.people_answered} of {p.people_asked} have answered</p>}
      </div>
      {p.text && <p className="break-words whitespace-pre-line">{p.text}</p>}
      <p className="text-sm text-muted-foreground flex gap-2">
        {p.anonymous ? <EyeOff size={15} className="shrink-0 mt-0.5" aria-hidden /> : <UserRound size={15} className="shrink-0 mt-0.5" aria-hidden />}
        {p.anonymous
          ? 'Anonymous: nobody sees who wrote what. HR and management see all answers together once the poll is closed, if at least 5 people have answered.'
          : 'With names: HR and management see who answered what.'}
      </p>
      {(p.my_turn || canManage) && (
        <div className="flex flex-wrap gap-2">
          {p.my_turn && <Button size="sm" variant={open === 'form' ? 'outline' : 'default'} onClick={() => setOpen(open === 'form' ? null : 'form')} aria-expanded={open === 'form'}>{open === 'form' ? 'Answer later' : 'Answer'}</Button>}
          {canManage && (
            <>
              <Button variant="outline" size="sm" onClick={() => setOpen(open === 'results' ? null : 'results')} aria-expanded={open === 'results'}><ChartNoAxesColumn /> {open === 'results' ? 'Hide the results' : 'Results'}</Button>
              {!p.closed && <Button variant="outline" size="sm" onClick={() => onAsk('close')}><Lock /> Close now</Button>}
              <Button variant="outline" size="sm" onClick={() => onAsk('remove')} aria-label={`Remove ${p.title}`} title="Remove"><Trash2 /></Button>
            </>
          )}
        </div>
      )}
      {open === 'form' && p.my_turn && <PollForm poll={p} />}
      {open === 'results' && canManage && <PollResults poll={p} />}
    </Card>
  );
}
