import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useAskPartner, useRemovePartner, useSpaces } from '../../hooks/useCommunitySpaces';
import type { Partner, Space } from '../../services/communitySpaceService';
import { Badge } from '../ui/badge';
import { Button } from '../ui/button';
import { Label } from '../ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../ui/select';
import { ConfirmDialog } from './ConfirmDialog';
import { canRunJoint } from './NewJointDialog';

/** Which communities run this joint space, for its admins: who still has to answer, asking another one, and leaving. */
export function JointPartners({ space }: { space: Space }) {
  const { data = [] } = useSpaces();
  const [next, setNext] = useState('');
  const [going, setGoing] = useState<Partner | null>(null);
  const ask = useAskPartner(space.slug);
  const remove = useRemovePartner(space.slug);
  const there = [...space.partners, ...space.invited_partners];
  const others = data.filter(other => canRunJoint(other) && !there.some(({ slug }) => slug === other.slug)).sort((one, other) => one.name.localeCompare(other.name));

  return (
    <div className="space-y-5">
      <ul className="space-y-2">
        {there.map(partner => {
          const isAsked = space.invited_partners.includes(partner);
          return (
            <li key={partner.slug} className="flex flex-wrap items-center gap-3 rounded-lg border border-border p-3">
              <Link to={`/community/${partner.slug}`} className="min-w-[min(180px,100%)] flex-1 break-words text-sm font-medium hover:underline">{partner.name}</Link>
              {isAsked && <Badge variant="outline" className="font-normal text-muted-foreground">Has to answer</Badge>}
              {isAsked && space.can_name_admins && (
                <Button
                  size="sm" variant="outline" className="cursor-pointer" disabled={remove.isPending} aria-label={`Take back the invitation to ${partner.name}`}
                  onClick={() => remove.mutate({ slug: partner.slug, leaves: false })}
                >
                  Take back
                </Button>
              )}
              {!isAsked && partner.you_run_it && space.partners.length > 1 && (
                <Button size="sm" variant="outline" className="cursor-pointer" aria-label={`${partner.name} leaves`} onClick={() => setGoing(partner)}>Leave</Button>
              )}
            </li>
          );
        })}
      </ul>
      {space.can_name_admins && others.length > 0 && there.length < 10 && (
        <div className="space-y-2">
          <Label htmlFor="joint-next">Ask another community</Label>
          <div className="flex flex-wrap gap-2">
            <Select value={next} onValueChange={setNext}>
              <SelectTrigger id="joint-next" className="w-full sm:w-72"><SelectValue placeholder="Choose a community" /></SelectTrigger>
              <SelectContent>{others.map(other => <SelectItem key={other.slug} value={other.slug}>{other.name}</SelectItem>)}</SelectContent>
            </Select>
            <Button className="cursor-pointer" disabled={!next || ask.isPending} onClick={() => ask.mutate(next, { onSuccess: () => setNext('') })}>Ask</Button>
          </div>
          <p className="text-xs text-muted-foreground">After a yes, its admins can read everything in this space, also what is already there.</p>
        </div>
      )}
      <ConfirmDialog
        open={!!going} title={`${going?.name} leaves?`} yes="Yes, leave" no="Stay" pending={remove.isPending} onClose={() => setGoing(null)}
        text={`Its admins then no longer decide here. Everything in the space stays, and people who joined it stay in it with the role they have: an owner can change that under Members. To come back, ${going?.name} needs a new invitation.`}
        onYes={() => going && remove.mutate({ slug: going.slug, leaves: true }, { onSettled: () => setGoing(null) })}
      />
    </div>
  );
}
