import { apiClient } from '../lib/apiClient';
import { HOME } from '../lib/api';
import type { Event } from '../types/db';
import type { SpaceColour } from './communitySpaceService';

/** Something new for a member: a post, an event or a resource. */
export interface FeedItem {
  kind: 'post' | 'event' | 'resource';
  item_id: string;
  title: string;
  /** The first part */
  text?: string | null;
  type?: string | null;
  /** Only of a post */
  author_name?: string | null;
  /** Only of an event, as in Event */
  event_date?: string | null;
  event_time?: string | null;
  timezone?: string | null;
  starts_at?: string | null;
  /** When it came to this member: something shared is new from the day it was shared */
  published_at: string;
  /** By a community this member is not in */
  is_shared: boolean;
  /** Null: an event or resource for all of VOCHE */
  community_id?: string | null;
  community_name?: string | null;
  /** Null: an open forum */
  community_slug?: string | null;
  community_short_name?: string | null;
  community_colour?: SpaceColour | null;
  community_logo?: string | null;
}

/** in_my_communities: it belongs to a community I am in, or was shared with one. */
export type CalendarEvent = Event & { in_my_communities: boolean };

export interface CalendarLink { key: string; created_at: string }

export const homeService = {
  feed: async (onlyMine: boolean, page: number): Promise<{ data: FeedItem[]; has_more: boolean }> =>
    (await apiClient.get(HOME.FEED, { params: { only_mine: onlyMine, page, limit: 6 } })).data,

  calendar: async (from: string, to: string): Promise<CalendarEvent[]> =>
    (await apiClient.get(HOME.CALENDAR, { params: { date_from: from, date_to: to } })).data,

  /** The private link to my calendar. Null: I have none */
  calendarLink: async (): Promise<CalendarLink | null> => (await apiClient.get(HOME.CALENDAR_LINK)).data,
  /** An older link stops working. */
  newCalendarLink: async (): Promise<CalendarLink> => (await apiClient.post(HOME.CALENDAR_LINK)).data,
  removeCalendarLink: async (): Promise<void> => { await apiClient.delete(HOME.CALENDAR_LINK); },
  /** What a calendar program opens. It does that without the website, so it is a full address. */
  calendarAddress: ({ key }: CalendarLink): string => new URL(apiClient.getUri({ url: HOME.CALENDAR_FILE(key) }), window.location.origin).href,
};
