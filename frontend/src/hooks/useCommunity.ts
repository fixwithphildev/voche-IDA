import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { useAuthContext } from '../contexts/AuthContext';
import { communityService } from '../services/communityService';
import { moderationService } from '../services/moderationService';
import type { CreatePostPayload, CreateReplyPayload } from '../services/communityService';
import type { Reaction } from '../types/db';
import { useErrorHandler } from './useErrorHandler';



// Fetch all communities 
export function useCommunities() {
  return useQuery({
    queryKey: ['communities'],
    queryFn: communityService.getCommunities,
    retry: false,
  });
}


// Fetch single community
export function useCommunityById(id: string | undefined) {
  return useQuery({
    queryKey: ['community', id],
    queryFn: () => communityService.getCommunityById(id!),
    enabled: !!id,
    retry: false,
  });
}

// Fetch global feed 
export function useCommunityFeed(params?: {
  page?: number;
  limit?: number;
  category?: string;
  sort?: string;
  following?: boolean;
}, options?: { enabled?: boolean }) {
  return useQuery({
    queryKey: ['community', 'feed', params],
    queryFn: () => communityService.getFeed(params),
    retry: false,
    enabled: options?.enabled,
  });
}

/** What the communities announce to everyone. */
export function useNews(params: { page: number; limit: number }) {
  return useQuery({
    queryKey: ['community', 'news', params],
    queryFn: () => communityService.getNews(params),
    placeholderData: old => old,
  });
}

// Fetch posts for a specific community
export function useCommunityPosts(communityId: string | undefined, params?: { page?: number; limit?: number; sort?: string }) {
  return useQuery({
    queryKey: ['community', communityId, 'posts', params],
    queryFn: () => communityService.getPosts(communityId!, params),
    enabled: !!communityId,
    retry: false,
  });
}

// Fetch a single post with details
export function usePostById(communityId: string | undefined, postId: string | undefined) {
  return useQuery({
    queryKey: ['community', communityId, 'posts', postId],
    queryFn: () => communityService.getPostById(communityId!, postId!),
    enabled: !!communityId && !!postId,
    retry: false,
  });
}

// Create a new post
export function useCreatePost(communityId: string) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();

  return useMutation({
    mutationFn: (payload: CreatePostPayload) =>
      communityService.createPost(communityId, payload),

    onSuccess: (result) => {
      queryClient.invalidateQueries({ queryKey: ['community'] });
      // The API wraps the post as { success, data }
      const post = (result as any)?.data ?? result;
      if (post?.moderation_status === 'pending') {
        toast.info('Your post is waiting for approval', {
          description: 'A moderator reads every post before others can see it. We will tell you when yours is published.',
          duration: 8000,
        });
        return;
      }
      toast.success('Discussion Created', {
        description: 'Your post has been published to the community.',
      });
    },

    onError: (err) => {
      handleError(err, 'Failed to create post. Please try again.');
    },
  });
}

/** React to a post or a reply. reaction: null takes theirs back. */
export function useReact(communityId: string) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();

  return useMutation({
    mutationFn: ({ reaction, ...target }: { postId?: string; replyId?: string; reaction: Reaction | null }) =>
      communityService.react(communityId, target, reaction),
    onError: (err) => handleError(err, 'Could not save your reaction. Please try again.'),
    // It counts as pending until the new numbers are here
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['community'] }),
  });
}

/** Hear about new replies in a discussion, or stop that. */
export function useFollowPost(communityId: string, postId: string) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();

  return useMutation({
    mutationFn: (following: boolean) => communityService.follow(communityId, postId, following),
    onSuccess: (_, following) => {
      toast.success(following ? 'You follow this discussion' : 'You no longer follow this discussion', {
        description: following ? 'We tell you when someone replies.' : undefined,
      });
    },
    onError: (err) => handleError(err, 'Could not change that. Please try again.'),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['community'] }),
  });
}

// Fetch replies for a post
export function useReplies(communityId: string | undefined, postId: string | undefined) {
  return useQuery({
    queryKey: ['community', communityId, 'posts', postId, 'replies'],
    queryFn: () => communityService.getReplies(communityId!, postId!),
    enabled: !!communityId && !!postId,
    retry: false,
  });
}

/** Whom you can mention with @. Nobody when it fails: then people just write on. */
export function usePeopleToMention(communityId: string | undefined, postId: string | undefined, search: string, enabled: boolean) {
  const { isAuthenticated } = useAuthContext();
  return useQuery({
    queryKey: ['people-to-mention', communityId, postId, search.trim().toLowerCase()],
    queryFn: () => communityService.getPeopleToMention(communityId!, search.trim(), postId),
    enabled: enabled && isAuthenticated && !!communityId,
    placeholderData: (old, query) => (query?.queryKey[1] === communityId && query?.queryKey[2] === postId ? old : undefined),
    staleTime: 60_000,
    retry: false,
  });
}

// Create a reply on a post
export function useCreateReply(communityId: string, postId: string) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();

  return useMutation({
    mutationFn: (payload: CreateReplyPayload) =>
      communityService.createReply(communityId, postId, payload),

    onSuccess: (reply) => {
      queryClient.invalidateQueries({
        queryKey: ['community', communityId, 'posts', postId, 'replies'],
      });

      queryClient.invalidateQueries({
        queryKey: ['community', communityId, 'posts', postId],
      });
      if (reply?.moderation_status === 'pending') {
        toast.info('Your reply is waiting for review', {
          description: 'A moderator will check it before other members can see it.',
          duration: 8000,
        });
        return;
      }
      toast.success('Reply Posted', {
        description: 'Your contribution has been added to the discussion.',
      });
    },

    onError: (err) => {
      handleError(err, 'Failed to post reply. Please try again.');
    },
  });
}

/** What a change of one's own post or reply says when it worked. */
function useOwnChange<Input>(change: (input: Input) => Promise<{ moderation_status?: string | null }>) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();

  return useMutation({
    mutationFn: change,
    onSuccess: (result) => {
      if (result?.moderation_status === 'pending') {
        toast.info('Your change is waiting for approval', {
          description: 'Others can see it again once a moderator has read it.',
          duration: 8000,
        });
      } else toast.success('Your change is saved');
    },
    onError: (err) => handleError(err, 'Could not save your change. Please try again.'),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['community'] }),
  });
}

export const useEditPost = (communityId: string, postId: string) =>
  useOwnChange((change: { title: string; content: string; mentions: string[] }) => communityService.editPost(communityId, postId, change));

export const useEditReply = (communityId: string) =>
  useOwnChange(({ replyId, ...change }: { replyId: string; content: string; mentions: string[] }) => communityService.editReply(communityId, replyId, change));

// Report content
export function useReportContent() {
  const { handleError } = useErrorHandler();

  return useMutation({
    mutationFn: moderationService.report,

    onSuccess: () => {
      toast.success('Report sent', {
        description: 'Thank you. A moderator will review it.',
      });
    },

    onError: (err) => {
      handleError(err, 'Could not submit report. Please try again.');
    },
  });
}

// Delete a post
export function useDeletePost(communityId: string) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();

  return useMutation({
    mutationFn: (postId: string) =>
      communityService.deletePost(communityId, postId),

    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['community'] });
      toast.success('Post Deleted', {
        description: 'Your post has been successfully deleted.',
      });
    },

    onError: (err) => {
      handleError(err, 'Failed to delete post. Please try again.');
    },
  });
}

// Delete a reply
export function useDeleteReply(communityId: string, postId: string) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();

  return useMutation({
    mutationFn: (replyId: string) =>
      communityService.deleteReply(communityId, replyId),

    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ['community', communityId, 'posts', postId, 'replies'],
      });
      queryClient.invalidateQueries({
        queryKey: ['community', communityId, 'posts', postId],
      });
      toast.success('Reply Deleted', {
        description: 'Your reply has been successfully deleted.',
      });
    },

    onError: (err) => {
      handleError(err, 'Failed to delete reply. Please try again.');
    },
  });
}