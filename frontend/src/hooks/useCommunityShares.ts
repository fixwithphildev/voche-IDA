import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { useAuthContext } from '../contexts/AuthContext';
import { communityShareService as service, type ReceivedShare, type ShareKind, type SharedPlace } from '../services/communityShareService';
import { useErrorHandler } from './useErrorHandler';

const KEY = ['community', 'shares'];

export function useSharedPlaces(kind: ShareKind, id: string, enabled: boolean) {
  const { user } = useAuthContext();
  return useQuery({ queryKey: [...KEY, kind, id, user?.id], queryFn: () => service.places(kind, id), enabled, retry: false });
}

/** Without a community: what was shared with all of VOCHE, for the VOCHE Team. */
export function useReceivedShares(community?: string) {
  const { user } = useAuthContext();
  return useQuery({ queryKey: [...KEY, 'received', community ?? null, user?.id], queryFn: () => service.received(community) });
}

function useShareChange<Input, Result>(change: (input: Input) => Promise<Result>, done: (result: Result, input: Input) => string) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  return useMutation({
    mutationFn: change,
    onSuccess: (result, input) => { toast.success(done(result, input)); },
    onError: err => handleError(err, 'That did not work. Please try again.'),
    // Also after a refusal: someone else may have decided or stopped it already
    onSettled: () => Promise.all(['community', 'event', 'events', 'resource', 'resources', 'admin'].map(key => queryClient.invalidateQueries({ queryKey: [key] }))),
  });
}

export interface ShareTarget { slug: string | null; name: string }

export const useShare = (kind: ShareKind, id: string) => useShareChange(
  (target: ShareTarget) => service.share(kind, id, target.slug),
  ({ status }, { slug, name }) => (status === 'accepted' ? `It now also shows in ${name}`
    : `Sent. It shows in ${name} once ${slug ? 'a moderator there' : 'the VOCHE Team'} says yes.`),
);

export const useStopShare = () => useShareChange(
  (place: SharedPlace) => service.stop(place.share_id),
  (_, { status }) => (status === 'accepted' ? 'It is no longer shared' : status === 'pending' ? 'You took it back' : 'You can ask again now'),
);

export const useDecideShare = () => useShareChange(
  ({ share, accept }: { share: ReceivedShare; accept: boolean }) => service.decide(share.share_id, accept),
  (_, { share, accept }) => (accept ? 'Accepted. It shows here now.' : share.status === 'accepted' ? 'Taken out' : 'Not accepted. We told the person who shared it.'),
);
