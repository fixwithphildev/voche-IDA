import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { useAuthContext } from '../contexts/AuthContext';
import {
  communityHostingService as service, type CommunityRequestDecision, type CommunityRequestText, type HostedCommunity, type Hosting,
  type NewCommunity, type WaitingCommunityRequest,
} from '../services/communityHostingService';
import { useErrorHandler } from './useErrorHandler';

const MINE = ['community', 'requests', 'mine'];
const ALL = ['admin', 'communities'];

/** What I asked for, the last one first. */
export function useMyCommunityRequests() {
  const { isAuthenticated, user } = useAuthContext();
  return useQuery({ queryKey: [...MINE, user?.id], queryFn: service.mine, enabled: isAuthenticated });
}

export function useAskForCommunity() {
  const queryClient = useQueryClient();
  const { user } = useAuthContext();
  const { handleError } = useErrorHandler();
  return useMutation({
    mutationFn: ({ request }: { request: CommunityRequestText; isChange: boolean }) => service.ask(request),
    onSuccess: (requests, { isChange }) => {
      queryClient.setQueryData([...MINE, user?.id], requests);
      toast.success(isChange ? 'Your changes are saved' : 'Your request is sent', { description: 'You get a notification when VOCHE has decided.' });
    },
    onError: error => {
      handleError(error, 'Your request could not be sent. Please try again.');
      queryClient.invalidateQueries({ queryKey: MINE }); // someone may have decided in the meantime
    },
  });
}

export function useTakeBackCommunityRequest() {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  return useMutation({
    mutationFn: service.takeBack,
    onSuccess: () => toast.success('You took your request back'),
    onError: error => handleError(error, 'That did not work. Please try again.'),
    onSettled: () => queryClient.invalidateQueries({ queryKey: MINE }),
  });
}

// ------------------------------------------------------------------
// The VOCHE admins
// ------------------------------------------------------------------
export const useCommunityHosting = () => useQuery({ queryKey: ALL, queryFn: service.overview });

function useHostingChange<Input, Result = void>(change: (input: Input) => Promise<Result>, done: (input: Input) => string, failed: string) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  return useMutation({
    mutationFn: change,
    onSuccess: (_, input) => toast.success(done(input)),
    onError: error => handleError(error, failed),
    // Also after a refusal: they may have changed their request, or someone else decided
    onSettled: () => Promise.all([
      queryClient.invalidateQueries({ queryKey: ['admin'] }),
      queryClient.invalidateQueries({ queryKey: ['community'] }),
    ]),
  });
}

export const useDecideCommunityRequest = () => useHostingChange(
  ({ request, decision }: { request: WaitingCommunityRequest; decision: CommunityRequestDecision }) => service.decide(request.id, decision),
  ({ request, decision }) => (decision.approve ? `${decision.name} is ready. ${request.display_name} is its owner, and was told.` : `${request.display_name} was told why.`),
  'Could not save the decision. Please try again.',
);

export const useStartCommunity = () => useHostingChange(
  (community: NewCommunity) => service.start(community), () => 'The community is ready. You are its owner.', 'Could not start the community. Please try again.',
);

export const useSetHosting = () => useHostingChange(
  ({ community, hosting }: { community: HostedCommunity; hosting: Hosting }) => service.setHosting(community.slug, hosting),
  ({ community }) => `Saved for ${community.name}`, 'Could not save that. Please try again.',
);

export const useOpenCommunityAgain = () => useHostingChange(
  (community: HostedCommunity) => service.openAgain(community.slug), community => `${community.name} is open again`, 'Could not open it again. Please try again.',
);
