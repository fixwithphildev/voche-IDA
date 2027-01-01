import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { topicService } from '../services/topicService';
import { useAuthContext } from '../contexts/AuthContext';
import { useErrorHandler } from './useErrorHandler';
import type { TopicHub } from '../types/blocks';

export function useTopics({ featured }: { featured?: boolean } = {}) {
  return useQuery({
    queryKey: ['topics', 'list', featured ?? 'all'],
    queryFn: () => topicService.list(featured),
    staleTime: 5 * 60 * 1000,
  });
}

export function useTopicHub(slug?: string) {
  const { user } = useAuthContext();
  return useQuery({
    // Who is signed in changes "following" and what is shown
    queryKey: ['topics', 'hub', slug, user?.id ?? 'visitor'],
    queryFn: () => topicService.hub(slug!),
    enabled: !!slug,
    // Keep the same topic on screen while it reloads for the signed-in member
    placeholderData: previous => (previous?.topic.slug === slug ? previous : undefined),
    retry: (count, error) => (error as { status?: number }).status !== 404 && count < 2,
  });
}

/** Follow a topic, or stop following it: mutate(isFollowingNow). */
export function useFollowTopic(topicId?: string) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  return useMutation({
    mutationFn: (following: boolean) =>
      following ? topicService.unfollow(topicId!) : topicService.follow(topicId!),
    onSuccess: (_, following) => {
      queryClient.setQueriesData<TopicHub>({ queryKey: ['topics', 'hub'] }, hub =>
        hub && hub.topic.id === topicId ? { ...hub, topic: { ...hub.topic, following: !following } } : hub,
      );
      toast.success(following ? 'You stopped following this topic' : 'You are following this topic');
      return queryClient.invalidateQueries({ queryKey: ['topics', 'hub'] });
    },
    onError: (err, following) =>
      handleError(err, following ? 'Could not unfollow. Please try again.' : 'Could not follow. Please try again.'),
  });
}

/** Every topic, also drafts and hidden ones. For admins. */
export function useAllTopics() {
  return useQuery({ queryKey: ['topics', 'all'], queryFn: topicService.all });
}

/** A topic to change: always the newest, and not refreshed while someone is writing. */
export function useTopicToChange(slug: string | null) {
  return useQuery({
    queryKey: ['topics', 'change', slug], queryFn: async () => (await topicService.hub(slug!)).topic, enabled: !!slug,
    gcTime: 0, staleTime: Infinity, retry: (count, error) => (error as { status?: number }).status !== 404 && count < 2,
  });
}
