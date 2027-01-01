import { apiClient } from '../lib/apiClient';
import { TOPICS } from '../lib/api';
import type { LinkChoice, LinkKind, TopicCard, TopicDetail, TopicHub, TopicRow, TopicValues } from '../types/blocks';

export const topicService = {
  /** Every topic, featured ones first. */
  list: async (featured?: boolean): Promise<TopicCard[]> =>
    (await apiClient.get(TOPICS.LIST, { params: { featured } })).data,

  hub: async (slug: string): Promise<TopicHub> => (await apiClient.get(TOPICS.BY_SLUG(slug))).data,

  follow: async (id: string): Promise<void> => {
    await apiClient.post(TOPICS.FOLLOW(id));
  },

  unfollow: async (id: string): Promise<void> => {
    await apiClient.delete(TOPICS.FOLLOW(id));
  },

  // For admins
  all: async (): Promise<TopicRow[]> => (await apiClient.get(TOPICS.ALL)).data,

  create: async (values: TopicValues & { is_published: boolean }): Promise<TopicDetail> =>
    (await apiClient.post(TOPICS.LIST, values)).data,

  /** version is the updated_at of the text that was changed: refused if someone else was faster. */
  update: async (id: string, change: Partial<TopicValues> & { is_published?: boolean; version?: string }): Promise<TopicDetail> =>
    (await apiClient.patch(TOPICS.ONE(id), change)).data,

  links: async (id: string, kind: LinkKind, filters: { linked: boolean; q: string; limit: number; offset: number }): Promise<{ items: LinkChoice[]; total: number }> =>
    (await apiClient.get(TOPICS.LINKS(id), { params: { ...filters, block_type: kind, q: filters.q || undefined } })).data,

  setLink: async (id: string, kind: LinkKind, blockId: string, linked: boolean): Promise<void> => {
    await apiClient.request({ method: linked ? 'put' : 'delete', url: TOPICS.LINK(id, kind, blockId) });
  },
};
