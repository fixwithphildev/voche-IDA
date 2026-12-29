import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Badge } from '../ui/badge';
import { Button } from '../ui/button';
import { Skeleton } from '../ui/skeleton';
import type { BackTo } from '../../hooks/useBackTo';
import { useDecideShare, useReceivedShares } from '../../hooks/useCommunityShares';
import type { ReceivedShare } from '../../services/communityShareService';
import { ConfirmDialog } from './ConfirmDialog';

const KINDS = { post: 'Post', event: 'Event', resource: 'Resource' } as const;
const kindOf = (share: ReceivedShare) => (share.is_announcement ? 'Announcement' : KINDS[share.kind]);

/** What other communities want to show here, and what already shows here. For the moderators of a community, or
 * without a community for the VOCHE Team: what is shared with all of VOCHE. */
export function ReceivedShares({ community, back }: { community?: string; back: BackTo }) {
  const { data = [], isLoading, error } = useReceivedShares(community);
  if (isLoading) return <Skeleton className="h-20 w-full" />;
  if (error) return <p role="alert" className="text-sm">They could not be loaded. Please try again later.</p>;
  const waiting = data.filter(share => share.status === 'pending');
  const shown = data.filter(share => share.status === 'accepted');
  return (
    <div className="space-y-6">
      {waiting.length === 0 ? <p className="text-sm text-muted-foreground">Nothing is waiting.</p>
        : <ul className="space-y-4">{waiting.map(share => <Waiting key={share.share_id} share={share} back={back} isNews={!community && share.is_announcement} />)}</ul>}
      {shown.length > 0 && (
        <div className="space-y-2">
          <h3 className="text-sm font-semibold">Shows here now</h3>
          <ul className="space-y-2">{shown.map(share => <Shown key={share.share_id} share={share} back={back} />)}</ul>
        </div>
      )}
    </div>
  );
}

function Facts({ share }: { share: ReceivedShare }) {
  return (
    <p className="break-words text-xs text-muted-foreground">
      From {share.from_name}{share.shared_by_name && ` · Shared by ${share.shared_by_name}`} · {new Date(share.created_at).toLocaleDateString()}
    </p>
  );
}

function Waiting({ share, back, isNews }: { share: ReceivedShare; back: BackTo; isNews: boolean }) {
  const decide = useDecideShare();
  return (
    <li className="space-y-3 rounded-lg border border-border p-4">
      <div className="space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="secondary">{kindOf(share)}</Badge>
          {share.event_date && <span className="text-sm">{new Date(`${share.event_date}T00:00`).toLocaleDateString()}</span>}
        </div>
        <h3 className="break-words font-semibold"><Link to={share.link} state={{ back }} className="hover:underline">{share.title}</Link></h3>
        <Facts share={share} />
      </div>
      {share.text && <p className="max-h-60 overflow-y-auto whitespace-pre-wrap break-words text-sm" tabIndex={0}>{share.text}</p>}
      {isNews && <p className="text-sm text-muted-foreground">If you accept it, everyone sees it in the news on the front page, also people without an account.</p>}
      <div className="flex flex-wrap gap-2">
        <Button size="sm" className="cursor-pointer" disabled={decide.isPending} aria-label={`Accept ${share.title}`} onClick={() => decide.mutate({ share, accept: true })}>Accept</Button>
        <Button size="sm" variant="outline" className="cursor-pointer" disabled={decide.isPending} aria-label={`Do not accept ${share.title}`} onClick={() => decide.mutate({ share, accept: false })}>Do not accept</Button>
      </div>
    </li>
  );
}

function Shown({ share, back }: { share: ReceivedShare; back: BackTo }) {
  const [asking, setAsking] = useState(false);
  const decide = useDecideShare();
  return (
    <li className="flex flex-wrap items-center gap-3 rounded-lg border border-border p-3">
      <div className="min-w-[min(180px,100%)] flex-1 space-y-1">
        <p className="break-words text-sm font-medium"><Link to={share.link} state={{ back }} className="hover:underline">{share.title}</Link></p>
        <Facts share={share} />
      </div>
      <Badge variant="outline" className="font-normal text-muted-foreground">{kindOf(share)}</Badge>
      <Button size="sm" variant="outline" className="cursor-pointer" aria-label={`Take out ${share.title}`} onClick={() => setAsking(true)}>Take out</Button>
      <ConfirmDialog
        open={asking} title="Take it out?" yes="Yes, take it out" pending={decide.isPending} onClose={() => setAsking(false)}
        onYes={() => decide.mutate({ share, accept: false }, { onSettled: () => setAsking(false) })}
        text={`Then "${share.title}" no longer shows here. It stays in ${share.from_name}, and we tell the person who shared it.${share.kind === 'event' ? ' People who registered from here can no longer open it, unless they can see it in another community.' : ''}`}
      />
    </li>
  );
}
