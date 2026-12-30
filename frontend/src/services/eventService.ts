import { apiClient } from '../lib/apiClient';
import { EVENTS } from '../lib/api';
import type { Event, ApiResponse, EventSuggestion } from '../types/db';

export const eventService = {
  /** The events for all of VOCHE, or those of one community. */
  getAll: async (communityId?: string): Promise<Event[]> => {
    const response = await apiClient.get<ApiResponse<Event[]>>(EVENTS.LIST, { params: { community_id: communityId } });
    return response.data.data;
  },

  getById: async (id: string): Promise<Event> => {
    const response = await apiClient.get<any>(EVENTS.DETAILS(id));
    return response.data?.data ?? response.data;
  },

  register: async (id: string): Promise<void> => {
    await apiClient.post(EVENTS.REGISTER(id));
  },

  cancelRegistration: async (id: string): Promise<void> => {
    await apiClient.delete(EVENTS.REGISTER(id));
  },

  /** Ids of the events the logged-in user is registered for. */
  getMyEventIds: async (): Promise<string[]> => {
    const response = await apiClient.get(EVENTS.MY_EVENTS, { params: { limit: 100 } });
    const items: { event_id: string }[] = response.data?.data ?? [];
    return items.map(item => item.event_id);
  },

  /** The address of its calendar file. The phone or computer opens it itself, so it is a link and not a request. */
  calendarFile: ({ event_id, calendar_key }: Event): string =>
    apiClient.getUri({ url: EVENTS.CALENDAR_FILE(event_id), params: { key: calendar_key ?? undefined } }),

  /** Everything the logged-in user suggested, also what is not published. */
  getMySuggestions: async (): Promise<Event[]> => {
    const response = await apiClient.get(EVENTS.MY_SUGGESTIONS, { params: { limit: 100 } });
    return response.data.data;
  },

  /** Members' suggestions wait for approval. Those of admins, and of moderators in their community, are published at once. */
  suggest: async (suggestion: EventSuggestion): Promise<Event> => {
    const response = await apiClient.post<Event>(EVENTS.LIST, suggestion);
    return response.data;
  },

  // The rest is for the VOCHE Team, and in a community also for its moderators

  /** Tells everyone who registered when the date, the time, the place or the link changes. */
  change: async (id: string, event: EventSuggestion): Promise<{ people_told: number }> => {
    const response = await apiClient.put(EVENTS.DETAILS(id), event);
    return response.data;
  },

  /** Tells everyone who registered. */
  cancel: async (id: string, reason: string): Promise<{ people_told: number }> => {
    const response = await apiClient.post(EVENTS.CANCEL(id), { reason });
    return response.data;
  },

  /** Tells everyone who registered, the first time. */
  setRecording: async (id: string, link: string): Promise<{ people_told: number }> => {
    const response = await apiClient.put(EVENTS.RECORDING(id), { link, people_agreed: true });
    return response.data;
  },

  removeRecording: async (id: string): Promise<void> => {
    await apiClient.delete(EVENTS.RECORDING(id));
  },

  /** A PDF or a link. Tells everyone who registered, the first time. */
  setSlides: async (id: string, slides: { file: File } | { link: string }): Promise<{ people_told: number }> => {
    const response = await apiClient.putForm(EVENTS.SLIDES(id), slides);
    return response.data;
  },

  removeSlides: async (id: string): Promise<void> => {
    await apiClient.delete(EVENTS.SLIDES(id));
  },

  whoRegistered: async (id: string): Promise<{ user_id: string; name: string }[]> => {
    const response = await apiClient.get(EVENTS.REGISTRATIONS(id));
    return response.data.data;
  },
};

export default eventService;