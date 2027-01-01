import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { ArrowLeft, Link2, Plus, Search, X } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Input } from '../../components/ui/input';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { topicService } from '../../services/topicService';
import type { LinkChoice, LinkKind, TopicRow } from '../../types/blocks';
import { EmptyState, LoadingCards, Pager, ToneBadge } from './AdminParts';
import { useSearch } from './useWriting';
import { Switcher } from './WritingParts';

const KINDS: Record<LinkKind, { many: string; page: string }> = {
  trial: { many: 'Trials', page: '/trials' }, guide: { many: 'Guides', page: '/guides' },
  event: { many: 'Events', page: '/events' }, resource: { many: 'Resources', page: '/resources' },
};
const PER_PAGE = 20;

/** Which trials, guides, events and resources belong to a topic. Every click is saved at once. */
export default function TopicLinks({ topic, onDone }: { topic: TopicRow; onDone: () => void }) {
  const [kind, setKind] = useState<LinkKind>('trial');
  const [linked, setLinked] = useState(true);
  const [typed, setTyped] = useState('');
  const [page, setPage] = useState(1);
  const search = useSearch(typed);
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  useEffect(() => setPage(1), [kind, linked, search]);

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ['topics', 'links', topic.id, kind, linked, search, page],
    queryFn: () => topicService.links(topic.id, kind, { linked, q: search, limit: PER_PAGE, offset: (page - 1) * PER_PAGE }),
    // The list stays while the next page comes, but never the list of another kind
    placeholderData: (previous, query) => (query?.queryKey[3] === kind && query.queryKey[4] === linked ? keepPreviousData(previous) : undefined),
  });
  const pages = data ? Math.ceil(data.total / PER_PAGE) : 1;
  // The last one of a page was taken out
  useEffect(() => { if (data && page > 1 && !data.items.length) setPage(Math.max(1, pages)); }, [data, page, pages]);

  const change = useMutation({
    mutationFn: (item: LinkChoice) => topicService.setLink(topic.id, kind, item.id, !linked),
    onSuccess: (_, item) => {
      queryClient.invalidateQueries({ queryKey: ['guides'] });
      toast.success(linked ? 'Taken out of the topic' : 'Added to the topic', { description: item.title });
      return queryClient.invalidateQueries({ queryKey: ['topics'] });
    },
    onError: error => handleError(error),
  });
  const many = KINDS[kind].many.toLowerCase();

  return (
    <div className="space-y-4">
      <div className="space-y-2">
        <Button variant="ghost" size="sm" className="-ml-3" onClick={onDone}><ArrowLeft /> All topics</Button>
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="min-w-0 break-words text-xl font-semibold">What belongs to {topic.name}</h2>
          {!topic.is_published && <ToneBadge tone="gray">Not public</ToneBadge>}
        </div>
        <p className="max-w-2xl text-sm text-muted-foreground">
          Every click is saved at once. Requests choose their topics themselves, and a review belongs to the topics of its trial.
        </p>
      </div>

      <div className="flex flex-wrap gap-3">
        <Switcher
          label="What to show" value={kind} onChange={setKind}
          options={(Object.keys(KINDS) as LinkKind[]).map(id => ({ id, label: `${KINDS[id].many} (${topic.links[id] ?? 0})` }))}
        />
        <Switcher
          label="In the topic, or to add" value={linked ? 'in' : 'add'} onChange={id => setLinked(id === 'in')}
          options={[{ id: 'in', label: 'In this topic' }, { id: 'add', label: 'Add more' }]}
        />
      </div>
      <div className="relative">
        <Search className="absolute left-3 top-3.5 h-4 w-4 text-muted-foreground" aria-hidden="true" />
        <Input type="search" aria-label={`Search ${many} by title`} placeholder={`Search ${many} by title`} value={typed} maxLength={200} className="pl-10" onChange={e => setTyped(e.target.value)} />
      </div>

      {isLoading ? <LoadingCards /> : !data ? (
        <div className="flex flex-wrap items-center gap-3 text-sm" role="alert">
          <p className="text-muted-foreground">{isError ? 'The list could not be loaded.' : ''}</p>
          <Button size="sm" variant="outline" onClick={() => refetch()}>Try again</Button>
        </div>
      ) : data.items.length === 0 ? (
        <EmptyState
          icon={<Link2 size={28} />} title={search ? `No ${many} with these words` : linked ? `No ${many} in this topic yet` : `There are no other ${many} to add`}
          text={search ? 'Try other words from the title.' : linked ? 'Choose “Add more” to find some.' : 'Only what is public can be added.'}
        />
      ) : (
        <>
          <Card className="p-0">
            <ul className="divide-y divide-border">
              {data.items.map(item => (
                <li key={item.id} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 p-4">
                  <div className="min-w-[min(240px,100%)] flex-1 space-y-1">
                    <p className="break-words font-medium">
                      {/* A guide is found by its address, which isn't in this list */}
                      {kind === 'guide' ? item.title : <Link to={`${KINDS[kind].page}/${item.id}`} className="hover:underline">{item.title}</Link>}
                    </p>
                    {item.note && <p className="break-words text-xs text-muted-foreground">{item.note}</p>}
                  </div>
                  {!item.is_public && <ToneBadge tone="gray">Not public now</ToneBadge>}
                  <Button size="sm" variant="outline" disabled={change.isPending} aria-label={`${linked ? 'Take out' : 'Add'} ${item.title}`} onClick={() => change.mutate(item)}>
                    {linked ? <><X /> Take out</> : <><Plus /> Add</>}
                  </Button>
                </li>
              ))}
            </ul>
          </Card>
          <Pager page={page} pages={pages} onChange={setPage} />
        </>
      )}
    </div>
  );
}
