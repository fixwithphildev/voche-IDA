import { useState } from 'react';
import { Plus, Users } from 'lucide-react';
import { useClosedCommittees, useReopenCommittee, useSpaces } from '../../hooks/useCommunitySpaces';
import type { Space } from '../../services/communitySpaceService';
import { Button } from '../ui/button';
import { Card } from '../ui/card';
import { Skeleton } from '../ui/skeleton';
import { NewCommitteeDialog } from './NewCommitteeDialog';
import { SpaceCard } from './SpaceCard';

/** The committees, boards and teams inside one community. Its admins make them here. */
export function SpaceCommittees({ space }: { space: Space }) {
  const { data = [], isLoading, error } = useSpaces();
  const [making, setMaking] = useState(false);
  const committees = data.filter(other => other.parent_slug === space.slug);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-xl text-sm text-muted-foreground">
          Each has its own members, discussions, events and resources. You can join one without being a member of {space.name}.
        </p>
        {space.can_manage && <Button className="cursor-pointer gap-2" onClick={() => setMaking(true)}><Plus size={18} />New committee</Button>}
      </div>
      {isLoading ? <Skeleton className="h-40 w-full rounded-xl" /> : error ? (
        <Card role="alert" className="p-10 text-center text-muted-foreground">The committees could not be loaded. Please try again later.</Card>
      ) : committees.length === 0 ? (
        <Card className="space-y-2 border-dashed p-10 text-center shadow-none">
          <Users size={40} className="mx-auto text-muted-foreground opacity-40" aria-hidden="true" />
          <p className="text-sm text-muted-foreground">There are no committees here yet.</p>
        </Card>
      ) : (
        <ul className="grid gap-4 md:grid-cols-2">
          {committees.map(committee => <li key={committee.slug} className="grid min-w-0"><SpaceCard space={committee} /></li>)}
        </ul>
      )}
      {space.can_manage && <ClosedCommittees slug={space.slug} />}
      {making && <NewCommitteeDialog space={space} open onClose={() => setMaking(false)} />}
    </div>
  );
}

function ClosedCommittees({ slug }: { slug: string }) {
  const { data = [] } = useClosedCommittees(slug);
  const reopen = useReopenCommittee(slug);
  if (data.length === 0) return null;
  return (
    <Card className="space-y-4 p-6">
      <div>
        <h2 className="text-lg font-semibold">Closed committees</h2>
        <p className="text-sm text-muted-foreground">Only the admins see this list. Nothing in them was deleted, and their members are the same.</p>
      </div>
      <ul className="space-y-3">
        {data.map(committee => (
          <li key={committee.slug} className="flex flex-wrap items-center justify-between gap-3">
            <span className="min-w-0 break-words font-medium">{committee.name}</span>
            <Button
              variant="outline" size="sm" className="cursor-pointer" disabled={reopen.isPending}
              aria-label={`Open ${committee.name} again`} onClick={() => reopen.mutate(committee.slug)}
            >
              Open it again
            </Button>
          </li>
        ))}
      </ul>
    </Card>
  );
}
