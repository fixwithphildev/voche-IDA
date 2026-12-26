import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { AlertTriangle, ExternalLink, Newspaper, PartyPopper, Pencil, Pin, PinOff, Plus, Trash2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type NewsPost, type StaffMe } from '../../services/staffService';
import { DecisionDialog, EmptyState, LoadingCards, ToneBadge } from '../Admin/AdminParts';
import { formatDate, timeAgo } from '../Admin/adminUtils';
import NewsDialog from './NewsDialog';
import PickOne from './PickOne';
import { newsFor, shortName, STAFF_KEY } from './staffRoles';

/** News for everyone, my body and my department, and a welcome for those who start. */
export default function StaffNews({ me }: { me: StaffMe }) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [open, setOpen] = useState<NewsPost | 'new' | null>(null);
  const [removing, setRemoving] = useState<NewsPost | null>(null);
  const [bodyId, setBodyId] = useState('');
  const news = useQuery({ queryKey: [...STAFF_KEY, 'news'], queryFn: staffService.news, staleTime: 0 });

  // It is on the screen now, so the number on the tab can go. The labels stay until they come back
  const asOf = news.data?.as_of;
  const hasNew = !!news.data?.posts.some(p => p.is_new);
  useEffect(() => {
    if (!asOf || !hasNew) return;
    staffService.newsSeen(asOf)
      .then(() => queryClient.invalidateQueries({ queryKey: [...STAFF_KEY, 'me'] }))
      .catch(() => { /* It stays new, and is tried again next time */ });
  }, [asOf, hasNew, queryClient]);

  const pin = useMutation({
    mutationFn: (p: NewsPost) => staffService.editNews(p.id, { pinned: !p.pinned }),
    onSuccess: async (p) => {
      await queryClient.invalidateQueries({ queryKey: STAFF_KEY });
      toast.success(p.pinned ? 'It stays on top now' : 'It is not pinned any more');
    },
    onError: (err) => handleError(err, 'The post could not be changed.'),
  });
  const remove = useMutation({
    mutationFn: (p: NewsPost) => staffService.removeNews(p.id),
    onSuccess: async () => { await queryClient.invalidateQueries({ queryKey: STAFF_KEY }); toast.success('The post is removed'); },
    onError: (err) => handleError(err, 'The post could not be removed.'),
    onSettled: () => setRemoving(null),
  });

  if (news.isLoading) return <LoadingCards />;
  if (!news.data) return <EmptyState icon={<AlertTriangle size={22} />} title="Could not load the news" text="Check your connection and try again." />;

  const { posts, audiences } = news.data;
  const shown = posts.filter(p => !bodyId || !p.org_id || p.org_id === bodyId);
  const severalBodies = me.bodies.length > 1;
  return (
    <section className="space-y-5 max-w-3xl">
      {(severalBodies || audiences.length > 0) && (
        <div className="flex flex-wrap items-end justify-between gap-3">
          {severalBodies && (
            <div className="w-full sm:w-56">
              <PickOne
                id="news-body" label="What a body reads" none="All news" value={bodyId} onChange={setBodyId}
                options={me.bodies.map(b => ({ id: b.org_id, name: shortName(b) }))}
              />
            </div>
          )}
          {audiences.length > 0 && <Button className="w-full sm:w-auto" onClick={() => setOpen('new')}><Plus /> Post news</Button>}
        </div>
      )}

      {shown.length === 0 ? (
        <EmptyState
          icon={<Newspaper size={22} />} title="No news yet"
          text={audiences.length > 0 ? 'Post the first one. New colleagues are welcomed here by themselves on the day they start.'
            : 'News from management, your body and your department is here, and a welcome for new colleagues.'}
        />
      ) : (
        <ul className="space-y-4">
          {shown.map(p => (
            <li key={p.id}>
              <Post
                post={p} severalBodies={severalBodies} pinning={pin.isPending}
                onEdit={() => setOpen(p)} onPin={() => pin.mutate(p)} onRemove={() => setRemoving(p)}
              />
            </li>
          ))}
        </ul>
      )}

      {open && <NewsDialog key={open === 'new' ? 'new' : open.id} post={open === 'new' ? null : open} audiences={audiences} onClose={() => setOpen(null)} />}
      <DecisionDialog
        config={removing && {
          title: 'Remove this post?', description: `"${removing.title}" disappears for everyone, and it can't be brought back.`,
          confirmLabel: 'Remove', destructive: true, reason: 'none',
        }}
        pending={remove.isPending} onCancel={() => setRemoving(null)} onConfirm={() => { if (removing) remove.mutate(removing); }}
      />
    </section>
  );
}

const isLong = (text: string) => text.length > 600 || text.split('\n').length > 10;

function Post({ post: p, severalBodies, pinning, onEdit, onPin, onRemove }: {
  post: NewsPost; severalBodies: boolean; pinning: boolean; onEdit: () => void; onPin: () => void; onRemove: () => void;
}) {
  const [whole, setWhole] = useState(!isLong(p.text));
  const from = p.welcome ? null : [p.author_name ?? 'The IT department', p.author_title].filter(Boolean).join(', ');
  return (
    <Card className={`p-5 ${p.pinned ? 'border-primary-color/50' : ''}`}>
      <article className="flex gap-4">
        {p.welcome && (
          <div className="shrink-0 w-10 h-10 rounded-full bg-primary-color/10 text-primary-color flex items-center justify-center" aria-hidden>
            <PartyPopper size={20} />
          </div>
        )}
        <div className="flex-1 min-w-0 space-y-3">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="font-semibold text-lg leading-snug break-words min-w-0">{p.title}</h2>
              {p.is_new && <ToneBadge tone="green">New</ToneBadge>}
              {p.pinned && <ToneBadge tone="blue"><Pin size={12} aria-hidden /> Pinned</ToneBadge>}
            </div>
            <p className="text-sm text-muted-foreground break-words">
              {from && <>{from} · </>}
              <time dateTime={p.created_at} title={formatDate(p.created_at)}>{timeAgo(p.created_at)}</time>
              {p.edited_at && <span title={formatDate(p.edited_at)}> · changed</span>}
              {` · For ${newsFor(p, severalBodies)}`}
            </p>
          </div>
          <p className={`break-words whitespace-pre-line ${whole ? '' : 'line-clamp-6'}`}>{p.text}</p>
          {isLong(p.text) && (
            <button type="button" onClick={() => setWhole(!whole)} aria-expanded={whole} className="block text-sm font-medium text-primary hover:underline cursor-pointer min-h-11 md:min-h-0">
              {whole ? 'Show less' : 'Read all of it'}
            </button>
          )}
          {p.link && (
            <a href={p.link} target="_blank" rel="noopener noreferrer" className="text-sm text-primary hover:underline flex w-fit items-center gap-1.5 break-all">
              <ExternalLink size={14} className="shrink-0" aria-hidden /> {p.link.replace(/^https?:\/\/(www\.)?/i, '').replace(/\/$/, '')}
            </a>
          )}
          {(p.can_edit || p.can_pin || p.can_remove) && (
            <div className="flex flex-wrap gap-2 pt-1">
              {p.can_edit && <Button variant="outline" size="sm" onClick={onEdit} aria-label={`Change: ${p.title}`}><Pencil /> Change</Button>}
              {p.can_pin && (
                <Button variant="outline" size="sm" onClick={onPin} disabled={pinning} aria-label={`${p.pinned ? 'Unpin' : 'Pin'}: ${p.title}`}>
                  {p.pinned ? <><PinOff /> Unpin</> : <><Pin /> Pin</>}
                </Button>
              )}
              {p.can_remove && <Button variant="outline" size="sm" onClick={onRemove} aria-label={`Remove: ${p.title}`} title="Remove"><Trash2 /></Button>}
            </div>
          )}
        </div>
      </article>
    </Card>
  );
}
