import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { trialService } from '../services/trialService';
import { useAuthContext } from '../contexts/AuthContext';
import type { ReviewInput } from '../types/blocks';

/** The page opens with a few reviews; "See all" then loads the rest in bigger pages. */
const FIRST_PAGE = 3;
const NEXT_PAGE = 50;

export function useReviews(trialId: string) {
  const { user } = useAuthContext();
  return useInfiniteQuery({
    // Who is signed in decides which review is "mine"
    queryKey: ['reviews', trialId, user?.id ?? 'visitor'],
    queryFn: ({ pageParam }) =>
      trialService.getReviews(trialId, pageParam === 0 ? FIRST_PAGE : NEXT_PAGE, pageParam),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => {
      const loaded = pages.reduce((sum, page) => sum + page.reviews.length, 0);
      return last.reviews.length > 0 && loaded < last.count ? loaded : undefined;
    },
  });
}

export function useCreateReview(trialId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (review: ReviewInput) => trialService.createReview(trialId, review),
    // The form shows the message itself, so no toast on top of it
    onError: () => {},
    onSuccess: () => {
      toast.success('Thank you. Your experience is now on this page.');
      return queryClient.invalidateQueries({ queryKey: ['reviews', trialId] });
    },
  });
}
