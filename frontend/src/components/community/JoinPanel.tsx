import { useState, type FormEvent } from 'react';
import { Loader2 } from 'lucide-react';
import { Button } from '../ui/button';
import { Card } from '../ui/card';
import { Label } from '../ui/label';
import { Textarea } from '../ui/textarea';
import { useAuthContext } from '../../contexts/AuthContext';
import { useJoinSpace, useLeaveSpace } from '../../hooks/useCommunitySpaces';
import type { Space } from '../../services/communitySpaceService';
import { kindOf } from './spaceInfo';

/** For someone who is not in the community yet: its rules, and how to come in. */
export function JoinPanel({ space, invite }: { space: Space; invite?: string }) {
  const { isAuthenticated, openAuthModal } = useAuthContext();
  const [note, setNote] = useState('');
  const join = useJoinSpace(space.slug);
  const takeBack = useLeaveSpace(space.slug);
  const kind = kindOf(space);

  if (space.my_status === 'requested') {
    return (
      <Card className="space-y-3 p-6">
        <h2 className="text-lg font-semibold">You asked to join</h2>
        <p className="text-sm text-muted-foreground">An admin will answer. We will send you a notification.</p>
        <Button variant="outline" className="cursor-pointer" onClick={() => takeBack.mutate('take back')} disabled={takeBack.isPending}>Take my request back</Button>
      </Card>
    );
  }
  if (space.finished_at && !space.invited && !space.can_manage) return null; // nobody new comes in
  if (space.joining === 'invite' && !space.invited && !space.can_manage) {
    return (
      <Card className="space-y-2 p-6">
        <h2 className="text-lg font-semibold">You need an invitation</h2>
        <p className="text-sm text-muted-foreground">Only people with an invitation link from one of its admins can join this {kind}.</p>
      </Card>
    );
  }

  // An admin of VOCHE runs every community, so nobody has to let them in
  const asks = !space.can_manage && (space.my_status === 'removed' || (space.joining !== 'open' && !space.invited));
  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!isAuthenticated) {
      openAuthModal(space.invited ? 'Sign in or create an account first. Then open your invitation link again.' : `Sign in to your Voche account to join a ${kind}.`);
    } else if (!join.isPending) {
      join.mutate({ invite, note: note.trim() || undefined });
    }
  };

  return (
    <Card className="p-6">
      <form onSubmit={handleSubmit} className="space-y-4">
        <h2 className="text-lg font-semibold">{space.invited ? `You are invited to this ${kind}` : asks ? `Ask to join this ${kind}` : `Join this ${kind}`}</h2>
        {space.rules && (
          <div className="space-y-1 rounded-lg bg-muted/40 p-4">
            <h3 className="text-sm font-semibold">Its rules</h3>
            <p className="whitespace-pre-wrap break-words text-sm text-muted-foreground">{space.rules}</p>
          </div>
        )}
        {asks && isAuthenticated && (
          <div className="space-y-2">
            <Label htmlFor="join-note">Tell the admins who you are (you can leave this empty)</Label>
            <Textarea id="join-note" value={note} onChange={e => setNote(e.target.value)} maxLength={500} className="min-h-[80px] resize-none" />
          </div>
        )}
        <p className="text-sm text-muted-foreground">
          Its members will see your display name, your picture, your role and when you joined.{asks && ' Its admins also see them when you ask.'}
        </p>
        <Button type="submit" className="cursor-pointer gap-2" disabled={join.isPending}>
          {join.isPending && <Loader2 size={16} className="animate-spin" />}{asks ? 'Ask to join' : 'Join'}
        </Button>
      </form>
    </Card>
  );
}
