import { apiClient } from '../lib/apiClient';
import { TOPICS } from '../lib/api';
import type { TopicCard, TopicHub } from '../types/blocks';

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
};
