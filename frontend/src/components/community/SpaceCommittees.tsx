import { useState } from 'react';
import { Plus, Users } from 'lucide-react';
import { useClosedCommittees, useReopenCommittee, useSpaces } from '../../hooks/useCommunitySpaces';
import type { CommitteeAddress, Space } from '../../services/communitySpaceService';
import { Button } from '../ui/button';
import { Card } from '../ui/card';
import { Skeleton } from '../ui/skeleton';
import { NewCommitteeDialog } from './NewCommitteeDialog';
import { SpaceCard } from './SpaceCard';

/** The committees, boards and teams inside a community, or (groups) the working groups inside a community or committee.
 * Its admins make them here. */
export function SpaceCommittees({ space, groups = false }: { space: Space; groups?: boolean }) {
  const { data = [], isLoading, error } = useSpaces();
  const [making, setMaking] = useState(false);
  const inside = data.filter(other => other.parent_slug === space.slug && other.is_group === groups);
  // What is finished goes to the end
  const sorted = [...inside.filter(other => !other.finished_at), ...inside.filter(other => other.finished_at)];
  const kind = groups ? 'working group' : 'committee';

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-xl text-sm text-muted-foreground">
          {groups
            ? 'Small groups that get one thing done, such as a position paper or an event. Each has its own members, chat, discussions, events and resources.'
            : 'Each has its own members, discussions, events and resources.'} You can join one without being a member of {space.name}.
        </p>
        {space.can_manage && <Button className="cursor-pointer gap-2" onClick={() => setMaking(true)}><Plus size={18} />New {kind}</Button>}
      </div>
      {isLoading ? <Skeleton className="h-40 w-full rounded-xl" /> : error ? (
        <Card role="alert" className="p-10 text-center text-muted-foreground">The {kind}s could not be loaded. Please try again later.</Card>
      ) : sorted.length === 0 ? (
        <Card className="space-y-2 border-dashed p-10 text-center shadow-none">
          <Users size={40} className="mx-auto text-muted-foreground opacity-40" aria-hidden="true" />
          <p className="text-sm text-muted-foreground">There are no {kind}s here yet.</p>
        </Card>
      ) : (
        <ul className="grid gap-4 md:grid-cols-2">
          {sorted.map(other => <li key={other.slug} className="grid min-w-0"><SpaceCard space={other} /></li>)}
        </ul>
      )}
      {space.can_manage && <ClosedSpaces slug={space.slug} kinds={`${kind}s`} which={one => one.is_group === groups && !one.is_joint} />}
      {making && <NewCommitteeDialog space={space} isGroup={groups} open onClose={() => setMaking(false)} />}
    </div>
  );
}

/** kinds: "committees" */
export function ClosedSpaces({ slug, kinds, which }: { slug: string; kinds: string; which: (one: CommitteeAddress) => boolean }) {
  const { data = [] } = useClosedCommittees(slug);
  const reopen = useReopenCommittee(slug);
  const closed = data.filter(which);
  if (closed.length === 0) return null;
  return (
    <Card className="space-y-4 p-6">
      <div>
        <h2 className="text-lg font-semibold">Closed {kinds}</h2>
        <p className="text-sm text-muted-foreground">Only the admins see this list. Nothing in them was deleted, and their members are the same.</p>
      </div>
      <ul className="space-y-3">
        {closed.map(one => (
          <li key={one.slug} className="flex flex-wrap items-center justify-between gap-3">
            <span className="min-w-0 break-words font-medium">{one.name}</span>
            <Button
              variant="outline" size="sm" className="cursor-pointer" disabled={reopen.isPending}
              aria-label={`Open ${one.name} again`} onClick={() => reopen.mutate(one)}
            >
              Open it again
            </Button>
          </li>
        ))}
      </ul>
    </Card>
  );
}
