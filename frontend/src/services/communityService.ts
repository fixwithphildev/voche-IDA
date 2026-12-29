import { apiClient } from '../lib/apiClient';
import { COMMUNITY } from '../lib/api';
import type { Community, ForumPost, Comment } from '../types/db';
import type { SpaceColour } from './communitySpaceService';


export interface CreatePostPayload {
  title: string;
  content: string;
  post_type: string;
  tags: string[];
  /** Whose name is in the text, after an @ */
  mentions?: string[];
}

export interface CreateReplyPayload {
  content: string;
  parent_comment_id?: string;
  mentions?: string[];
}

export interface PersonToMention {
  user_id: string;
  display_name: string;
  avatar?: string | null;
  is_verified_hcp: boolean;
}


/** An announcement that a community shared with all of VOCHE. */
export interface NewsItem {
  post_id: string;
  community_id: string;
  title: string;
  /** The first part */
  text?: string | null;
  published_at: string;
  community_name: string;
  community_slug: string;
  community_short_name?: string | null;
  community_colour: SpaceColour;
  community_logo?: string | null;
}

export const communityService = {
  // Communities
  async getCommunities(): Promise<Community[]> {
    const response = await apiClient.get(COMMUNITY.LIST);
    return response.data?.data ?? response.data;
  },

  async getCommunityById(id: string): Promise<Community> {
    const response = await apiClient.get(COMMUNITY.GET(id));
    return response.data?.data ?? response.data;
  },

  async getNews(params: { page: number; limit: number }): Promise<{ data: NewsItem[]; meta: { total: number; pages: number } }> {
    return (await apiClient.get(COMMUNITY.NEWS, { params })).data;
  },

  // Posts
  async getFeed(params?: {
    page?: number;
    limit?: number;
    category?: string;
    sort?: string;
  }): Promise<{ data: ForumPost[]; meta: any }> {
    const response = await apiClient.get(COMMUNITY.FEED, { params });
    return response.data;
  },

  async getPosts(communityId: string, params?: { page?: number; limit?: number; sort?: string }): Promise<{ data: ForumPost[]; meta: any }> {
    const response = await apiClient.get(COMMUNITY.POSTS(communityId), { params });
    return response.data;
  },

  async getPostById(communityId: string, postId: string): Promise<ForumPost> {
    const response = await apiClient.get(
      COMMUNITY.POST_DETAILS(communityId, postId),
    );
    const { post, replies_hidden, can_share } = response.data;
    return { ...post, replies_hidden, can_share };
  },

  async createPost(
    communityId: string,
    payload: CreatePostPayload,
  ): Promise<ForumPost> {
    const response = await apiClient.post(
      COMMUNITY.POSTS(communityId),
      payload,
    );
    return response.data;
  },

  async likePost(communityId: string, postId: string): Promise<void> {
    await apiClient.post(COMMUNITY.LIKE_POST(communityId, postId));
  },

  async unlikePost(communityId: string, postId: string): Promise<void> {
    await apiClient.post(COMMUNITY.UNLIKE_POST(communityId, postId));
  },

  // Replies
  async getReplies(communityId: string, postId: string): Promise<Comment[]> {
    const response = await apiClient.get(
      COMMUNITY.REPLIES(communityId, postId),
    );
    return response.data;
  },

  async getPeopleToMention(communityId: string, search: string, postId?: string): Promise<PersonToMention[]> {
    return (await apiClient.get(COMMUNITY.PEOPLE_TO_MENTION(communityId), { params: { search: search || undefined, post_id: postId } })).data;
  },

  async createReply(
    communityId: string,
    postId: string,
    payload: CreateReplyPayload,
  ): Promise<Comment> {
    const response = await apiClient.post(
      COMMUNITY.REPLIES(communityId, postId),
      payload,
    );
    return response.data;
  },

  async likeReply(communityId: string, replyId: string): Promise<void> {
    await apiClient.post(COMMUNITY.LIKE_REPLY(communityId, replyId));
  },

  async unlikeReply(communityId: string, replyId: string): Promise<void> {
    await apiClient.post(COMMUNITY.UNLIKE_REPLY(communityId, replyId));
  },

  async deletePost(communityId: string, postId: string): Promise<void> {
    await apiClient.delete(COMMUNITY.DELETE_POST(communityId, postId));
  },

  async deleteReply(communityId: string, replyId: string): Promise<void> {
    await apiClient.delete(COMMUNITY.DELETE_REPLY(communityId, replyId));
  },
};