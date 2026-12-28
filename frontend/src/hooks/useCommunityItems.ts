import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { useAuthContext } from '../contexts/AuthContext';
import { adminService } from '../services/adminService';
import type { Space } from '../services/communitySpaceService';
import { eventService } from '../services/eventService';
import { resourceService } from '../services/resourceService';
import { useErrorHandler } from './useErrorHandler';

export type ItemKind = 'event' | 'resource';

// The keys start with 'events' and 'resources', so a change to one of them refreshes these lists too

export function useSpaceEvents(communityId: string) {
  const { user } = useAuthContext();
  return useQuery({ queryKey: ['events', 'community', communityId, user?.id], queryFn: () => eventService.getAll(communityId) });
}

export function useSpaceResources(communityId: string, page: number) {
  const { user } = useAuthContext();
  return useQuery({
    queryKey: ['resources', 'community', communityId, user?.id, page],
    queryFn: () => resourceService.getAll({ communityId, page, limit: 10, sort: 'newest' }),
    placeholderData: old => old,
  });
}

/** What this person sent in here that is not published (yet). */
export function useMyWaitingItems(space: Space, kind: ItemKind) {
  const { user } = useAuthContext();
  const { data = [] } = useQuery({
    queryKey: [`${kind}s`, 'sent-in', user?.id],
    queryFn: async () => (kind === 'event'
      ? (await eventService.getMySuggestions()).map(event => ({ ...event, id: event.event_id }))
      : (await resourceService.getMine()).data.map(resource => ({ ...resource, id: resource.resource_id }))),
    enabled: space.can_write && !!user,
  });
  return data.filter(item => item.community_slug === space.slug && item.approval_status !== 'approved');
}

/** For its moderators: what members sent in. */
export function useWaitingItems(space: Space) {
  const options = { enabled: space.can_moderate };
  const events = useQuery({
    queryKey: ['events', 'waiting', space.community_id], queryFn: () => adminService.getPendingEvents(1, space.community_id), ...options,
  });
  const resources = useQuery({
    queryKey: ['resources', 'waiting', space.community_id], queryFn: () => adminService.getPendingResources(1, space.community_id), ...options,
  });
  return {
    events: events.data?.data ?? [],
    resources: resources.data?.data ?? [],
    isLoading: events.isLoading || resources.isLoading,
    isError: events.isError || resources.isError,
  };
}

export function useDecideItem(kind: ItemKind, id: string) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  return useMutation({
    mutationFn: ({ publish, reason }: { publish: boolean; reason: string }) => {
      const answer = publish ? { decision: 'approve' as const } : { decision: 'reject' as const, reason };
      return kind === 'event' ? adminService.decideEvent(id, answer) : adminService.decideResource(id, answer);
    },
    onSuccess: (_, { publish }) => {
      toast.success(`${kind === 'event' ? 'Event' : 'Resource'} ${publish ? 'published' : 'not published'}. We told the member.`);
    },
    onError: err => handleError(err, 'Could not save your decision. Please try again.'),
    // Also after a refusal: someone else may have decided already
    onSettled: () => [`${kind}s`, 'community', 'admin'].forEach(key => queryClient.invalidateQueries({ queryKey: [key] })),
  });
}
