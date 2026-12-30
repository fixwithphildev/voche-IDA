import { apiClient } from '../lib/apiClient';
import { CONNECTIONS, MESSAGING } from '../lib/api';
import type { PrivateLink } from '../lib/privateLinks';
import type {
  BlockedPerson, Chat, Connection, ConnectionRequests, Message, MessagePage, MessagePermission, Relationship, Unread,
} from '../types/messaging';

export const messagingService = {
  // ------------------------------------------------------------------
  // Connections and blocks
  // ------------------------------------------------------------------
  connections: async (): Promise<Connection[]> => (await apiClient.get(CONNECTIONS.LIST)).data,

  connectionRequests: async (): Promise<ConnectionRequests> => (await apiClient.get(CONNECTIONS.REQUESTS)).data,

  /** If they already asked me, this accepts their request. */
  connect: async (userId: string): Promise<Connection> =>
    (await apiClient.post(CONNECTIONS.LIST, { user_id: userId })).data,

  accept: async (id: string): Promise<Connection> => (await apiClient.post(CONNECTIONS.ACCEPT(id))).data,

  decline: async (id: string): Promise<Connection> => (await apiClient.post(CONNECTIONS.DECLINE(id))).data,

  /** End a connection, or take back my request. */
  removeConnection: async (id: string): Promise<void> => {
    await apiClient.delete(CONNECTIONS.BY_ID(id));
  },

  blocked: async (): Promise<BlockedPerson[]> => (await apiClient.get(CONNECTIONS.BLOCKS)).data,

  block: async (userId: string): Promise<void> => {
    await apiClient.post(CONNECTIONS.BLOCKS, { user_id: userId });
  },

  unblock: async (userId: string): Promise<void> => {
    await apiClient.delete(CONNECTIONS.BLOCK(userId));
  },

  // ------------------------------------------------------------------
  // Who can message me, and where I stand with someone
  // ------------------------------------------------------------------
  settings: async (): Promise<{ message_permission: MessagePermission }> => (await apiClient.get(MESSAGING.SETTINGS)).data,

  saveSettings: async (permission: MessagePermission): Promise<{ message_permission: MessagePermission }> =>
    (await apiClient.put(MESSAGING.SETTINGS, { message_permission: permission })).data,

  relationship: async (userId: string, requestId?: string): Promise<Relationship> =>
    (await apiClient.get(MESSAGING.PERSON(userId), { params: requestId ? { request_id: requestId } : {} })).data,

  // ------------------------------------------------------------------
  // Chats and messages
  // ------------------------------------------------------------------
  chats: async (): Promise<Chat[]> => (await apiClient.get(MESSAGING.CHATS)).data,

  unread: async (): Promise<Unread> => (await apiClient.get(MESSAGING.UNREAD)).data,

  chat: async (id: string): Promise<Chat> => (await apiClient.get(MESSAGING.CHAT(id))).data,

  /** The chat with someone (about a Request, if given), created the first time. */
  openDirect: async (userId: string, requestId?: string): Promise<Chat> =>
    (await apiClient.post(MESSAGING.DIRECT, { user_id: userId, ...(requestId && { request_id: requestId }) })).data,

  /** For a Request: its author with people who answered. Without one: with my connections, and it needs a title. */
  createGroup: async ({ requestId, memberIds, title }: { requestId?: string; memberIds: string[]; title?: string }): Promise<Chat> =>
    (await apiClient.post(MESSAGING.GROUP, { member_ids: memberIds, ...(requestId && { request_id: requestId }), ...(title && { title }) })).data,

  renameChat: async (id: string, title: string): Promise<Chat> => (await apiClient.patch(MESSAGING.CHAT(id), { title })).data,

  /** A quiet chat has no pop-ups or emails, and isn't counted in the menu. */
  setQuiet: async (id: string, quiet: boolean): Promise<Unread> => (await apiClient.put(MESSAGING.QUIET(id), { quiet })).data,

  addMembers: async (id: string, userIds: string[]): Promise<Chat> =>
    (await apiClient.post(MESSAGING.MEMBERS(id), { user_ids: userIds })).data,

  /** Leave (my own id), or take someone out of a chat I run. */
  removeMember: async (id: string, userId: string): Promise<void> => {
    await apiClient.delete(MESSAGING.MEMBER(id, userId));
  },

  markRead: async (id: string): Promise<Unread> => (await apiClient.post(MESSAGING.READ(id))).data,

  messages: async (id: string, before?: string): Promise<MessagePage> =>
    (await apiClient.get(MESSAGING.MESSAGES(id), { params: { limit: 50, ...(before && { before }) } })).data,

  send: async (id: string, body: string, files: File[] = []): Promise<Message> => {
    if (files.length === 0) return (await apiClient.post(MESSAGING.MESSAGES(id), { body })).data;
    const form = new FormData();
    form.append('body', body);
    files.forEach(file => form.append('files', file));
    return (await apiClient.post(MESSAGING.FILES(id), form, { headers: { 'Content-Type': 'multipart/form-data' } })).data;
  },

  fileLink: async (id: string, fileId: string): Promise<PrivateLink> => (await apiClient.get(MESSAGING.FILE(id, fileId))).data,

  deleteMessage: async (id: string, messageId: string): Promise<Message> =>
    (await apiClient.delete(MESSAGING.MESSAGE(id, messageId))).data,
};

export default messagingService;
