import { useState } from 'react';
import { Handshake, Plus } from 'lucide-react';
import { useAnswerJoint, useJointInvitations, useSpaces } from '../../hooks/useCommunitySpaces';
import type { JointInvitation, Space } from '../../services/communitySpaceService';
import { Button } from '../ui/button';
import { Card } from '../ui/card';
import { Skeleton } from '../ui/skeleton';
import { NewJointDialog } from './NewJointDialog';
import { ClosedSpaces } from './SpaceCommittees';
import { SpaceCard } from './SpaceCard';
import { namesAbove, VISIBILITIES } from './spaceInfo';

/** The spaces that this community runs together with others. Its admins start them here, and answer other communities. */
export function SpaceJoint({ space }: { space: Space }) {
  const { data = [], isLoading, error } = useSpaces();
  const [making, setMaking] = useState(false);
  const joint = data.filter(other => other.partners.some(partner => partner.slug === space.slug));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-xl text-sm text-muted-foreground">
          Spaces that {space.name} runs together with other communities. Each has its own members, discussions, events and resources. You can join
          one without being a member of {space.name}.
        </p>
        {space.can_manage && <Button className="cursor-pointer gap-2" onClick={() => setMaking(true)}><Plus size={18} />New joint space</Button>}
      </div>
      {space.can_manage && space.waiting_joint > 0 && <Invitations space={space} />}
      {isLoading ? <Skeleton className="h-40 w-full rounded-xl" /> : error ? (
        <Card role="alert" className="p-10 text-center text-muted-foreground">The joint spaces could not be loaded. Please try again later.</Card>
      ) : joint.length === 0 ? (
        <Card className="space-y-2 border-dashed p-10 text-center shadow-none">
          <Handshake size={40} className="mx-auto text-muted-foreground opacity-40" aria-hidden="true" />
          <p className="text-sm text-muted-foreground">There are no joint spaces here yet.</p>
        </Card>
      ) : (
        <ul className="grid gap-4 md:grid-cols-2">
          {joint.map(other => <li key={other.slug} className="grid min-w-0"><SpaceCard space={other} /></li>)}
        </ul>
      )}
      {space.can_manage && <ClosedSpaces slug={space.slug} kinds="joint spaces" which={one => one.is_joint} />}
      {making && <NewJointDialog space={space} open onClose={() => setMaking(false)} />}
    </div>
  );
}

function Invitations({ space }: { space: Space }) {
  const { data = [], isLoading, error } = useJointInvitations(space.slug);
  return (
    <Card className="space-y-4 p-6">
      <div>
        <h2 className="text-lg font-semibold">Run a space together?</h2>
        <p className="text-sm text-muted-foreground">
          After a yes, the admins of {space.name} can do in it what its owners can, and its page shows that {space.name} helps to run it.
          {space.my_status === 'active' && ' Whoever says yes joins it as an owner.'} {space.name} can leave again later.
        </p>
      </div>
      {isLoading ? <Skeleton className="h-20 w-full" /> : error ? <p role="alert" className="text-sm">The invitations could not be loaded. Please try again later.</p>
        : <ul className="space-y-4">{data.map(invitation => <Invitation key={invitation.slug} slug={space.slug} invitation={invitation} />)}</ul>}
    </Card>
  );
}

function Invitation({ slug, invitation }: { slug: string; invitation: JointInvitation }) {
  const answer = useAnswerJoint(slug);
  const { name } = invitation;
  return (
    <li className="space-y-3 rounded-lg border border-border p-4">
      <div className="space-y-1">
        <h3 className="break-words font-semibold">{name}</h3>
        <p className="break-words text-xs text-muted-foreground">
          {invitation.run_by.length > 0 && `Run by ${namesAbove(...invitation.run_by)} · `}{VISIBILITIES[invitation.visibility].label} · Asked
          on {new Date(invitation.asked_at).toLocaleDateString()}
        </p>
      </div>
      {invitation.description && <p className="whitespace-pre-wrap break-words text-sm">{invitation.description}</p>}
      <div className="flex flex-wrap gap-2">
        <Button size="sm" className="cursor-pointer" disabled={answer.isPending} aria-label={`Yes, help to run ${name}`} onClick={() => answer.mutate({ space: invitation.slug, accept: true })}>Yes, run it together</Button>
        <Button size="sm" variant="outline" className="cursor-pointer" disabled={answer.isPending} aria-label={`No to ${name}`} onClick={() => answer.mutate({ space: invitation.slug, accept: false })}>No</Button>
      </div>
    </li>
  );
}
