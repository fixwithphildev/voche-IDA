import { apiClient } from '../lib/apiClient';
import { EVENTS } from '../lib/api';
import type { Event, ApiResponse, EventSuggestion } from '../types/db';

export const eventService = {
  getAll: async (): Promise<Event[]> => {
    const response = await apiClient.get<ApiResponse<Event[]>>(EVENTS.LIST);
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

  /** Members' suggestions wait for an admin's approval; admins' events are published at once. */
  suggest: async (suggestion: EventSuggestion): Promise<Event> => {
    const response = await apiClient.post<Event>(EVENTS.LIST, suggestion);
    return response.data;
  },

  /** The VOCHE Team only. Tells everyone who registered when the date, the time, the place or the link changes. */
  change: async (id: string, event: EventSuggestion): Promise<{ people_told: number }> => {
    const response = await apiClient.put(EVENTS.DETAILS(id), event);
    return response.data;
  },

  /** The VOCHE Team only. Tells everyone who registered. */
  cancel: async (id: string, reason: string): Promise<{ people_told: number }> => {
    const response = await apiClient.post(EVENTS.CANCEL(id), { reason });
    return response.data;
  },

  /** The VOCHE Team only. Tells everyone who registered, the first time. */
  setRecording: async (id: string, link: string): Promise<{ people_told: number }> => {
    const response = await apiClient.put(EVENTS.RECORDING(id), { link, people_agreed: true });
    return response.data;
  },

  /** The address of its calendar file. The phone or computer opens it itself, so it is a link and not a request. */
  calendarFile: (id: string): string => apiClient.getUri({ url: EVENTS.CALENDAR_FILE(id) }),

  removeRecording: async (id: string): Promise<void> => {
    await apiClient.delete(EVENTS.RECORDING(id));
  },
};

export default eventService;