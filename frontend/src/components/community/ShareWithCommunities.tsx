import { useState, type FormEvent } from 'react';
import { Forward, Loader2 } from 'lucide-react';
import { useShare, useSharedPlaces, useStopShare } from '../../hooks/useCommunityShares';
import { useSpaces } from '../../hooks/useCommunitySpaces';
import type { ShareKind, SharedPlace } from '../../services/communityShareService';
import type { SpaceSection, SpaceSummary } from '../../services/communitySpaceService';
import { Badge } from '../ui/badge';
import { Button } from '../ui/button';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '../ui/dialog';
import { Label } from '../ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../ui/select';
import { Skeleton } from '../ui/skeleton';

interface Item {
  kind: ShareKind;
  id: string;
  home: { slug: string; name: string };
  /** With all of VOCHE it is news, on the front page */
  isAnnouncement?: boolean;
}

const EVERYONE = '*'; // not the address of a community
const nameOf = (place: SharedPlace) => place.to_name ?? 'all of VOCHE';

/** What the people of another community can do with it */
const CAN: Record<ShareKind, string> = {
  post: 'read and like it, but not see or write replies',
  event: 'read it, register for it and join it',
  resource: 'read it and open its file or link, but not review it',
};

/** For whoever may share a post, an event or a resource of a community, or stop that (can_share). */
export function ShareWithCommunities({ className, ...item }: Item & { className?: string }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button variant="outline" className={`cursor-pointer gap-2 ${className ?? ''}`} onClick={() => setOpen(true)}>
        <Forward size={16} aria-hidden="true" />Share with a community
      </Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="sm:max-w-[520px]">
          <DialogHeader>
            <DialogTitle>Share this {item.isAnnouncement ? 'announcement' : item.kind}</DialogTitle>
            <DialogDescription>It stays in {item.home.name}, and also shows in the other community. People there can {CAN[item.kind]}.</DialogDescription>
          </DialogHeader>
          <Places {...item} />
        </DialogContent>
      </Dialog>
    </>
  );
}

function Places({ kind, id, home, isAnnouncement }: Item) {
  const { data, isLoading, error } = useSharedPlaces(kind, id, true);
  if (isLoading) return <Skeleton className="h-28 w-full" />;
  if (error || !data) return <p role="alert" className="text-sm">This could not be loaded. Please try again later.</p>;
  return (
    <div className="space-y-5">
      {data.shares.length > 0 && (
        <section className="space-y-2">
          <h3 className="text-sm font-semibold">Where it is shared</h3>
          <ul className="space-y-2">{data.shares.map(place => <Place key={place.share_id} kind={kind} place={place} />)}</ul>
        </section>
      )}
      {data.why_not ? <p className="text-sm text-muted-foreground">{data.why_not}.</p>
        : <NewShare key={data.shares.length} kind={kind} id={id} home={home} isAnnouncement={isAnnouncement} shares={data.shares} />}
    </div>
  );
}

const STATUS = {
  pending: { label: 'Waiting for a yes', stop: 'Take back' },
  accepted: { label: 'Shared', stop: 'Stop sharing' },
  declined: { label: 'Not accepted', stop: 'Allow asking again' },
} as const;

function Place({ kind, place }: { kind: ShareKind; place: SharedPlace }) {
  const [sure, setSure] = useState(false);
  const stop = useStopShare();
  const { label, stop: stopLabel } = STATUS[place.status];
  const name = nameOf(place);
  return (
    <li className="space-y-2 rounded-lg border border-border p-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <span className="min-w-[min(140px,100%)] flex-1 break-words text-sm font-medium first-letter:uppercase">{name}</span>
        <Badge variant={place.status === 'accepted' ? 'secondary' : 'outline'}>{label}</Badge>
        {place.can_stop && !sure && (
          <Button
            size="sm" variant="outline" className="cursor-pointer" disabled={stop.isPending} aria-label={`${stopLabel}: ${name}`}
            onClick={() => (place.status === 'accepted' ? setSure(true) : stop.mutate(place))}
          >{stopLabel}</Button>
        )}
      </div>
      {sure && (
        <div className="space-y-2">
          <p className="text-sm text-muted-foreground">
            Then it no longer shows in {name}.{kind === 'event' && ' People who registered from there can no longer open it or get the link to join, unless they can see it in another community.'}
          </p>
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="destructive" className="cursor-pointer" disabled={stop.isPending} onClick={() => stop.mutate(place)}>Yes, stop sharing</Button>
            <Button size="sm" variant="outline" className="cursor-pointer" autoFocus disabled={stop.isPending} onClick={() => setSure(false)}>Keep it shared</Button>
          </div>
        </div>
      )}
    </li>
  );
}

/** Not a hidden one: a share would tell others that it exists. */
const SECTION_OF: Record<ShareKind, SpaceSection> = { post: 'discussions', event: 'events', resource: 'resources' };

const canReceive = (kind: ShareKind, space: SpaceSummary, home: string, shares: SharedPlace[]) =>
  space.slug !== home && space.visibility !== 'hidden' && !space.finished_at && !space.sections_off.includes(SECTION_OF[kind]) && !shares.some(place => place.to_slug === space.slug);

function NewShare({ kind, id, home, isAnnouncement, shares }: Item & { shares: SharedPlace[] }) {
  const [chosen, setChosen] = useState('');
  const { data: spaces = [], isLoading, error } = useSpaces();
  const share = useShare(kind, id);
  const others = spaces.filter(space => canReceive(kind, space, home.slug, shares))
    .sort((one, other) => Number(!!one.parent_slug) - Number(!!other.parent_slug)); // committees and working groups last
  const withEveryone = !shares.some(place => !place.to_name);
  const space = others.find(other => other.slug === chosen);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (share.isPending || !chosen) return;
    share.mutate(space ? { slug: space.slug, name: space.name } : { slug: null, name: 'all of VOCHE' });
  };

  if (isLoading) return <Skeleton className="h-20 w-full" />;
  if (error) return <p role="alert" className="text-sm">The communities could not be loaded. Please try again later.</p>;
  if (others.length === 0 && !withEveryone) return <p className="text-sm text-muted-foreground">There is no other community to share it with.</p>;
  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <div className="space-y-2">
        <Label htmlFor="share-with">{shares.length > 0 ? 'Also share it with' : 'Share it with'}</Label>
        <Select value={chosen} onValueChange={setChosen}>
          <SelectTrigger id="share-with" aria-describedby="share-with-hint"><SelectValue placeholder="Choose a community" /></SelectTrigger>
          <SelectContent>
            {withEveryone && <SelectItem value={EVERYONE}>All of VOCHE{isAnnouncement && ' (news)'}</SelectItem>}
            {others.map(other => <SelectItem key={other.slug} value={other.slug}>{other.name}{other.parent_name && ` (${other.parent_name})`}</SelectItem>)}
          </SelectContent>
        </Select>
        <p id="share-with-hint" className="text-sm text-muted-foreground" aria-live="polite">
          {chosen && (
            <>
              {!space ? `Everyone can read it then, also people without an account${isAnnouncement ? ', and it is in the news on the front page' : ''}.`
                : space.visibility === 'public' ? `${space.name} is public, so everyone can read it then, also people without an account.`
                  : `The people who can read ${space.name} can read it then.`} It shows there once {space ? 'one of its moderators' : 'the VOCHE Team'} says yes.
            </>
          )}
        </p>
      </div>
      <div className="flex justify-end">
        <Button type="submit" className="cursor-pointer gap-2" disabled={share.isPending || !chosen}>
          {share.isPending && <Loader2 size={16} className="animate-spin" />}Share it
        </Button>
      </div>
    </form>
  );
}
