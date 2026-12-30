import { apiClient } from '../lib/apiClient';
import { COMMUNITY } from '../lib/api';
import type { PrivateLink } from '../lib/privateLinks';
import type { Community, ForumPost, Comment, Reaction } from '../types/db';
import type { SpaceColour } from './communitySpaceService';


export interface CreatePostPayload {
  title: string;
  content: string;
  post_type: string;
  tags: string[];
  /** Whose name is in the text, after an @ */
  mentions?: string[];
  files?: File[];
}

export interface CreateReplyPayload {
  content: string;
  parent_comment_id?: string;
  mentions?: string[];
  files?: File[];
}

/** A new post or reply. With files it is a form, with the text as JSON next to them. */
async function write(address: string, part: 'post' | 'reply', { files = [], ...text }: CreatePostPayload | CreateReplyPayload) {
  if (files.length === 0) return (await apiClient.post(address, text)).data;
  const form = new FormData();
  form.append(part, JSON.stringify(text));
  files.forEach(file => form.append('files', file));
  return (await apiClient.post(`${address}/with-files`, form, { headers: { 'Content-Type': 'multipart/form-data' } })).data;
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
    following?: boolean;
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
    const { post, replies_hidden, can_share, following } = response.data;
    return { ...post, replies_hidden, can_share, following };
  },

  async createPost(communityId: string, payload: CreatePostPayload): Promise<ForumPost> {
    return write(COMMUNITY.POSTS(communityId), 'post', payload);
  },

  /** On a post or a reply. reaction: null takes theirs back. */
  async react(communityId: string, target: { postId?: string; replyId?: string }, reaction: Reaction | null): Promise<void> {
    const { postId, replyId } = target;
    if (reaction) await apiClient.post(postId ? COMMUNITY.LIKE_POST(communityId, postId) : COMMUNITY.LIKE_REPLY(communityId, replyId!), { reaction });
    else await apiClient.post(postId ? COMMUNITY.UNLIKE_POST(communityId, postId) : COMMUNITY.UNLIKE_REPLY(communityId, replyId!));
  },

  async follow(communityId: string, postId: string, following: boolean): Promise<void> {
    await apiClient.put(COMMUNITY.FOLLOW(communityId, postId), { following });
  },

  async fileLink(communityId: string, postId: string, fileId: string): Promise<PrivateLink> {
    return (await apiClient.get(COMMUNITY.FILE(communityId, postId, fileId))).data;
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

  async createReply(communityId: string, postId: string, payload: CreateReplyPayload): Promise<Comment> {
    return write(COMMUNITY.REPLIES(communityId, postId), 'reply', payload);
  },

  /** mentions: only who was added */
  async editPost(communityId: string, postId: string, change: { title: string; content: string; mentions: string[] }): Promise<ForumPost> {
    return (await apiClient.patch(COMMUNITY.POST_DETAILS(communityId, postId), change)).data.data;
  },

  async editReply(communityId: string, replyId: string, change: { content: string; mentions: string[] }): Promise<Comment> {
    return (await apiClient.patch(COMMUNITY.REPLY(communityId, replyId), change)).data;
  },

  async deletePost(communityId: string, postId: string): Promise<void> {
    await apiClient.delete(COMMUNITY.DELETE_POST(communityId, postId));
  },

  async deleteReply(communityId: string, replyId: string): Promise<void> {
    await apiClient.delete(COMMUNITY.REPLY(communityId, replyId));
  },
};