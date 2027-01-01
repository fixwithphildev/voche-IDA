import { useQuery } from '@tanstack/react-query';
import { guideService } from '../services/guideService';
import { topicService } from '../services/topicService';
import { useAuthContext } from '../contexts/AuthContext';

const notFound = (error: unknown) => (error as { status?: number }).status === 404;

/** The directory. With a topic slug, its id is looked up first. */
export function useGuides(search: string, topicSlug: string | null) {
  const { user } = useAuthContext();
  const topic = useQuery({
    queryKey: ['topics', 'by-slug', topicSlug],
    queryFn: async () => (await topicService.hub(topicSlug!)).topic,
    enabled: !!topicSlug,
    retry: (count, error) => !notFound(error) && count < 2,
  });
  // An unknown topic shows every guide, with a note
  const ready = !topicSlug || !!topic.data || topic.isError;
  const guides = useQuery({
    // Who is signed in changes the order
    queryKey: ['guides', 'list', search, topic.data?.id ?? null, user?.id ?? 'visitor'],
    queryFn: () => guideService.list({ q: search, topicId: topic.data?.id }),
    enabled: ready,
  });
  return { guides, topic, isLoading: !ready || guides.isLoading };
}

export function useGuide(slug?: string) {
  return useQuery({
    queryKey: ['guides', 'detail', slug],
    queryFn: () => guideService.bySlug(slug!),
    enabled: !!slug,
    retry: (count, error) => !notFound(error) && count < 2,
  });
}

export function useTrialGuides(trialId: string) {
  const { user } = useAuthContext();
  return useQuery({
    queryKey: ['guides', 'trial', trialId, user?.id ?? 'visitor'],
    queryFn: () => guideService.forTrial(trialId),
  });
}

/** Every guide, also drafts and hidden ones. For admins. */
export function useAllGuides() {
  return useQuery({ queryKey: ['guides', 'all'], queryFn: guideService.all });
}

/** A guide to change: always the newest, and not refreshed while someone is writing. */
export function useGuideToChange(slug: string | null) {
  return useQuery({
    queryKey: ['guides', 'change', slug], queryFn: () => guideService.bySlug(slug!), enabled: !!slug,
    gcTime: 0, staleTime: Infinity, retry: (count, error) => !notFound(error) && count < 2,
  });
}
