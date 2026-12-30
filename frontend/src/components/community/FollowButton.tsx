import { Bell, BellRing } from 'lucide-react';
import { useAuthContext } from '../../contexts/AuthContext';
import { useFollowPost } from '../../hooks/useCommunity';
import { cn } from '../../lib/utils';
import { Button } from '../ui/button';

/** Hear about new replies in a discussion, or stop that. */
export function FollowButton({ communityId, postId, following }: { communityId: string; postId: string; following: boolean }) {
  const { isAuthenticated, openAuthModal } = useAuthContext();
  const follow = useFollowPost(communityId, postId);
  const isOn = follow.isPending ? follow.variables : following;
  return (
    <Button
      type="button" variant="ghost" size="sm" aria-pressed={isOn} aria-label="Follow this discussion"
      title={isOn ? 'You hear about new replies. Click to stop.' : 'Hear about new replies'}
      className={cn('h-8 cursor-pointer gap-1.5 px-2 text-sm', isOn ? 'bg-primary-color/10 text-primary-color hover:bg-primary-color/20 hover:text-primary-color' : 'text-muted-foreground')}
      onClick={() => {
        if (!isAuthenticated) openAuthModal('Sign in to your Voche account to follow a discussion.');
        else if (!follow.isPending) follow.mutate(!following);
      }}
    >
      {isOn ? <BellRing size={16} aria-hidden="true" /> : <Bell size={16} aria-hidden="true" />}
      {isOn ? 'Following' : 'Follow'}
    </Button>
  );
}
