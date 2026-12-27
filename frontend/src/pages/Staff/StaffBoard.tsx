import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { AlertTriangle, Gavel, Lock, Pencil, Plus, Trash2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type BoardItem, type BoardKind } from '../../services/staffService';
import { DecisionDialog, EmptyState, LoadingCards, ToneBadge } from '../Admin/AdminParts';
import { formatDate } from '../Admin/adminUtils';
import BoardDialog from './BoardDialog';
import { ALL_BOARD_KINDS, BOARD_KINDS, OUTCOMES } from './boardKinds';
import LongText, { OutsideLink } from './LongText';
import { dayText, STAFF_KEY } from './staffRoles';
import ViewSwitch from './ViewSwitch';

/** The papers, minutes and resolutions of the board. The server only lets its members in. */
export default function StaffBoard() {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [kind, setKind] = useState<BoardKind | 'all'>('all');
  const [open, setOpen] = useState<BoardItem | 'new' | null>(null);
  const [removing, setRemoving] = useState<BoardItem | null>(null);
  const room = useQuery({ queryKey: [...STAFF_KEY, 'board'], queryFn: staffService.boardRoom, staleTime: 0 });

  // It is on the screen now, so the number on the tab can go. The labels stay until they come back
  const asOf = room.data?.as_of;
  const hasNew = !!room.data?.items.some(i => i.is_new);
  useEffect(() => {
    if (!asOf || !hasNew) return;
    staffService.boardSeen(asOf)
      .then(() => queryClient.invalidateQueries({ queryKey: [...STAFF_KEY, 'me'] }))
      .catch(() => { /* It stays new, and is tried again next time */ });
  }, [asOf, hasNew, queryClient]);

  const remove = useMutation({
    mutationFn: (i: BoardItem) => staffService.removeBoardItem(i.id),
    onSuccess: async (_, i) => { await queryClient.invalidateQueries({ queryKey: STAFF_KEY }); toast.success(`${i.title} is removed`); },
    onError: (err) => handleError(err, 'This could not be removed.'),
    onSettled: () => setRemoving(null),
  });

  if (room.isLoading) return <LoadingCards />;
  if (!room.data) return <EmptyState icon={<AlertTriangle size={22} />} title="Could not load the board room" text="Check your connection and try again." />;

  const { items, members, can_edit } = room.data;
  const shown = items.filter(i => kind === 'all' || i.kind === kind);
  return (
    <section className="space-y-5 max-w-3xl">
      <Card className="p-4 text-sm flex gap-3">
        <Lock size={16} className="shrink-0 mt-0.5 text-muted-foreground" aria-hidden />
        <p className="min-w-0 break-words">
          Only the board can open this room: {members.map(m => `${m.full_name}${m.is_me ? ' (you)' : ''}${m.keeps ? ', who keeps the papers' : ''}`).join('; ')}.
        </p>
      </Card>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <ViewSwitch
          label="What to show" view={kind} onChange={setKind}
          views={[{ id: 'all' as const, label: 'All' }, ...ALL_BOARD_KINDS.map(k => ({ id: k, label: BOARD_KINDS[k].many }))]}
        />
        {can_edit && <Button className="w-full sm:w-auto" onClick={() => setOpen('new')}><Plus /> Add</Button>}
      </div>

      {shown.length === 0 ? (
        <EmptyState
          icon={<Gavel size={22} />} title="Nothing here yet"
          text={can_edit ? 'Add the first paper, minutes or resolution.' : 'The papers, minutes and resolutions of the board come here.'}
        />
      ) : (
        <ul className="space-y-4">
          {shown.map(i => <li key={i.id}><Item item={i} canEdit={can_edit} onEdit={() => setOpen(i)} onRemove={() => setRemoving(i)} /></li>)}
        </ul>
      )}

      {open && <BoardDialog key={open === 'new' ? 'new' : open.id} item={open === 'new' ? null : open} onClose={() => setOpen(null)} />}
      <DecisionDialog
        config={removing && {
          title: `Remove ${removing.title}?`, description: "It disappears for the whole board, and it can't be brought back. A file it links to stays where it is.",
          confirmLabel: 'Remove', destructive: true, reason: 'none',
        }}
        pending={remove.isPending} onCancel={() => setRemoving(null)} onConfirm={() => { if (removing) remove.mutate(removing); }}
      />
    </section>
  );
}

function Item({ item: i, canEdit, onEdit, onRemove }: { item: BoardItem; canEdit: boolean; onEdit: () => void; onRemove: () => void }) {
  const { icon: Icon, label, tone } = BOARD_KINDS[i.kind];
  return (
    <Card className="p-5">
      <article className="flex gap-4">
        <span className={`shrink-0 w-10 h-10 rounded-lg flex items-center justify-center ${tone}`} aria-hidden><Icon size={18} /></span>
        <div className="flex-1 min-w-0 space-y-3">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="font-semibold text-lg leading-snug break-words min-w-0">{i.title}</h2>
              {i.is_new && <ToneBadge tone="green">New</ToneBadge>}
              {i.outcome && <ToneBadge tone={OUTCOMES[i.outcome].tone}>{OUTCOMES[i.outcome].label}</ToneBadge>}
            </div>
            <p className="text-sm text-muted-foreground break-words">
              {label} · {dayText(i.dated)}{i.author_name && ` · added by ${i.author_name}`}{i.edited_at && ` · changed on ${formatDate(i.edited_at, false)}`}
            </p>
          </div>
          {i.text && <LongText text={i.text} />}
          {i.link && <OutsideLink link={i.link} />}
          {canEdit && (
            <div className="flex flex-wrap gap-2 pt-1">
              <Button variant="outline" size="sm" onClick={onEdit} aria-label={`Change ${i.title}`}><Pencil /> Change</Button>
              <Button variant="outline" size="sm" onClick={onRemove} aria-label={`Remove ${i.title}`} title="Remove"><Trash2 /></Button>
            </div>
          )}
        </div>
      </article>
    </Card>
  );
}
