import { useState, type DragEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { toast } from 'sonner';
import { Card } from '../../components/ui/card';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type FundingCall, type FundingList, type FundingStage } from '../../services/staffService';
import { ToneBadge } from '../Admin/AdminParts';
import { ALL_STAGES, deadlineNews, STAGES } from './fundingStages';
import { dayText, STAFF_KEY } from './staffRoles';

/** The calls under their stage. With a mouse, a call can be dragged to another one. */
export default function FundingBoard({ calls, severalBodies }: { calls: FundingCall[]; severalBodies: boolean }) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [dragged, setDragged] = useState<FundingCall | null>(null);
  const [over, setOver] = useState<FundingStage | null>(null);
  const key = [...STAFF_KEY, 'fundraising'];
  const move = useMutation({
    mutationFn: ({ call, stage }: { call: FundingCall; stage: FundingStage }) => staffService.setFundingStage(call.id, stage),
    onMutate: async ({ call, stage }) => { // it stays where it was dropped, and doesn't jump back first
      await queryClient.cancelQueries({ queryKey: key });
      queryClient.setQueryData<FundingList>(key, now => now && { ...now, calls: now.calls.map(c => (c.id === call.id ? { ...c, stage } : c)) });
    },
    onSuccess: (_, { stage }) => toast.success(`Moved to ${STAGES[stage].label}`),
    onError: (err) => handleError(err, 'The stage could not be changed.'),
    onSettled: () => queryClient.invalidateQueries({ queryKey: STAFF_KEY }),
  });
  const drop = (e: DragEvent, stage: FundingStage) => {
    e.preventDefault();
    if (dragged && dragged.stage !== stage) move.mutate({ call: dragged, stage });
    setDragged(null);
    setOver(null);
  };

  return (
    <div className="space-y-3">
      <p className="text-sm text-muted-foreground">
        <span className="hidden md:inline">Drag a call to another stage, or open it and choose the stage there.</span>
        <span className="md:hidden">Open a call to choose its stage.</span>
      </p>
      <div className="relative flex flex-col gap-6 md:flex-row md:gap-3 md:overflow-x-auto md:pb-4" role="group" aria-label="Calls by stage">
        {ALL_STAGES.map(stage => {
          const list = calls.filter(c => c.stage === stage);
          return (
            <section
              key={stage} aria-labelledby={`stage-${stage}`}
              onDragOver={e => { if (dragged) { e.preventDefault(); setOver(stage); } }}
              onDragLeave={e => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setOver(null); }}
              onDrop={e => drop(e, stage)}
              className={`md:w-60 md:shrink-0 md:rounded-xl md:border md:p-3 space-y-3 transition-colors ${list.length === 0 ? 'hidden md:block' : ''} ${
                over === stage && dragged?.stage !== stage ? 'border-primary-color bg-primary-color/10' : 'border-[hsl(var(--border))] md:bg-muted/30'}`}
            >
              <h2 id={`stage-${stage}`} className="flex items-center justify-between gap-2 text-sm font-semibold" title={STAGES[stage].hint}>
                <ToneBadge tone={STAGES[stage].tone}>{STAGES[stage].label}</ToneBadge>
                <span className="text-muted-foreground font-normal">{list.length}<span className="sr-only"> {list.length === 1 ? 'call' : 'calls'}</span></span>
              </h2>
              <ul className="space-y-3">
                {list.map(c => (
                  <li
                    key={c.id} draggable={c.can_edit}
                    onDragStart={e => { e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', c.title); setDragged(c); }}
                    onDragEnd={() => { setDragged(null); setOver(null); }}
                    className={`${c.can_edit ? 'md:cursor-grab' : ''} ${dragged?.id === c.id ? 'opacity-50' : ''}`}
                  >
                    <BoardCard call={c} severalBodies={severalBodies} />
                  </li>
                ))}
              </ul>
            </section>
          );
        })}
      </div>
    </div>
  );
}

/** A link and not a button: Firefox doesn't drag anything that begins on a button. */
function BoardCard({ call: c, severalBodies }: { call: FundingCall; severalBodies: boolean }) {
  const news = deadlineNews(c);
  return (
    <Card className="relative p-3 gap-0 flex flex-col space-y-1.5 text-sm hover:border-primary-color/50 transition-colors">
      <Link
        to={`/staff?tab=fundraising&show=stage&call=${c.id}`} draggable={false} onClick={() => window.scrollTo({ top: 0 })}
        className="font-semibold leading-snug break-words hover:text-primary-color after:absolute after:inset-0"
      >
        {c.title}
      </Link>
      <p className="text-muted-foreground break-words">{[severalBodies && c.body_name, c.funder].filter(Boolean).join(' · ')}</p>
      {c.next_deadline && <p className="flex flex-wrap items-center gap-1.5">{dayText(c.next_deadline)} {news && <ToneBadge tone={news.tone}>{news.text}</ToneBadge>}</p>}
      {c.people.length > 0 && <p className="break-words">{c.people.map(p => p.full_name).join(', ')}</p>}
    </Card>
  );
}
