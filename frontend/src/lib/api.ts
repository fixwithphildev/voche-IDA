/**
 * Voche API Constants
 * Aligned with backend/app/api/v1/ routes and routers.
 */

export const API_BASE = '/api/v1';

export const AUTH = {
  LOGIN: `${API_BASE}/auth/login`,
  GOOGLE: `${API_BASE}/auth/google`,
  LOGOUT: `${API_BASE}/auth/logout`,
  REGISTER: `${API_BASE}/auth/register`,
  ME: `${API_BASE}/auth/me`,
  FORGOT_PASSWORD: `${API_BASE}/auth/request-reset`,        
  RESET_PASSWORD: `${API_BASE}/auth/reset-password`,
  VERIFY_EMAIL: `${API_BASE}/auth/verify-email`,
};

export const USERS = {
  ME: `${API_BASE}/users/me`,
  ME_AVATAR: `${API_BASE}/users/me/avatar`,
  PROFILE: `${API_BASE}/users/profile`,
  ME_SAVED_TRIALS: `${API_BASE}/users/me/saved-trials`,
  NOTIFICATIONS: `${API_BASE}/notifications`,
  NOTIFICATION_PREFERENCES: `${API_BASE}/users/me/preferences/notifications`,
  ME_CANCEL_DELETION: `${API_BASE}/users/me/cancel-deletion`,
  ONBOARDING_COMPLETE: `${API_BASE}/users/onboarding/complete`,
  ME_EXPORT: `${API_BASE}/users/me/export`,
  ME_CONDUCT: `${API_BASE}/users/me/code-of-conduct`,
};

export const DOCTORS = {
  VERIFICATION: `${API_BASE}/doctors/verification`,
  VERIFICATION_UPLOAD: `${API_BASE}/doctors/verification/upload`,
  DOCUMENT: (id: string) => `${API_BASE}/doctors/verification/${id}/document`,
  // Admin review of licences
  PENDING: `${API_BASE}/doctors/verifications/pending`,
  REVIEW: (id: string) => `${API_BASE}/doctors/verifications/${id}`,
};

// Licences, organisations and company accounts reviewed by Security
export const VERIFICATIONS = {
  LIST: `${API_BASE}/verifications`,
  MINE: `${API_BASE}/verifications/mine`,
  ORGANISATION: (orgId: string) => `${API_BASE}/verifications/organisations/${orgId}`,
  COMPANY: `${API_BASE}/verifications/company`,
  DECIDE: (id: string) => `${API_BASE}/verifications/${id}`,
  DOCUMENT: (id: string) => `${API_BASE}/verifications/${id}/document`,
};

// The Request marketplace: posting, the Security check, answers, matches and ratings
export const REQUESTS = {
  LIST: `${API_BASE}/requests`,
  MINE: `${API_BASE}/requests/mine`,
  MY_ANSWERS: `${API_BASE}/requests/responses/mine`,
  REVIEW_QUEUE: `${API_BASE}/requests/review`,
  DEMAND: `${API_BASE}/requests/demand`,
  BY_ID: (id: string) => `${API_BASE}/requests/${id}`,
  SUBMIT: (id: string) => `${API_BASE}/requests/${id}/submit`,
  CANCEL: (id: string) => `${API_BASE}/requests/${id}/cancel`,
  CLOSE: (id: string) => `${API_BASE}/requests/${id}/close`,
  REVIEW: (id: string) => `${API_BASE}/requests/${id}/review`,
  ANSWERS: (id: string) => `${API_BASE}/requests/${id}/responses`,
  DECIDE: (id: string, answerId: string) => `${API_BASE}/requests/${id}/responses/${answerId}/decision`,
  WITHDRAW: (id: string, answerId: string) => `${API_BASE}/requests/${id}/responses/${answerId}/withdraw`,
  SUGGEST: (id: string, answerId: string) => `${API_BASE}/requests/${id}/responses/${answerId}/suggest`,
  ANSWER_FILE: (id: string, answerId: string, fileId: string) =>
    `${API_BASE}/requests/${id}/responses/${answerId}/files/${fileId}`,
  FEEDBACK: (id: string) => `${API_BASE}/requests/${id}/feedback`,
};

// Connections, blocks and who can message me
export const CONNECTIONS = {
  LIST: `${API_BASE}/connections`,
  REQUESTS: `${API_BASE}/connections/requests`,
  ACCEPT: (id: string) => `${API_BASE}/connections/${id}/accept`,
  DECLINE: (id: string) => `${API_BASE}/connections/${id}/decline`,
  BY_ID: (id: string) => `${API_BASE}/connections/${id}`,
  BLOCKS: `${API_BASE}/connections/blocks`,
  BLOCK: (userId: string) => `${API_BASE}/connections/blocks/${userId}`,
};

// People who asked to be found by other members
export const DIRECTORY = {
  LIST: `${API_BASE}/directory`,
  FILTERS: `${API_BASE}/directory/filters`,
  ME: `${API_BASE}/directory/me`,
  PERSON: (userId: string) => `${API_BASE}/directory/${userId}`,
  WAITING: `${API_BASE}/directory/waiting`,
  DECISION: (userId: string) => `${API_BASE}/directory/${userId}/decision`,
  TAKE_OUT: (userId: string) => `${API_BASE}/directory/${userId}/take-out`,
};

// Chats and messages
export const MESSAGING = {
  SETTINGS: `${API_BASE}/messaging/settings`,
  PERSON: (userId: string) => `${API_BASE}/messaging/people/${userId}`,
  CHATS: `${API_BASE}/messaging/chats`,
  UNREAD: `${API_BASE}/messaging/unread`,
  DIRECT: `${API_BASE}/messaging/chats/direct`,
  GROUP: `${API_BASE}/messaging/chats/group`,
  CHAT: (id: string) => `${API_BASE}/messaging/chats/${id}`,
  MEMBERS: (id: string) => `${API_BASE}/messaging/chats/${id}/members`,
  MEMBER: (id: string, userId: string) => `${API_BASE}/messaging/chats/${id}/members/${userId}`,
  READ: (id: string) => `${API_BASE}/messaging/chats/${id}/read`,
  QUIET: (id: string) => `${API_BASE}/messaging/chats/${id}/quiet`,
  MESSAGES: (id: string) => `${API_BASE}/messaging/chats/${id}/messages`,
  MESSAGE: (id: string, messageId: string) => `${API_BASE}/messaging/chats/${id}/messages/${messageId}`,
  FILES: (id: string) => `${API_BASE}/messaging/chats/${id}/files`,
  FILE: (id: string, fileId: string) => `${API_BASE}/messaging/chats/${id}/files/${fileId}`,
};

export const MODERATION = {
  REPORT: `${API_BASE}/moderation/reports`,
  QUEUE: `${API_BASE}/moderation/queue`,
  DECIDE: (reportId: string) => `${API_BASE}/moderation/reports/${reportId}/decide`,
  FILE: (reportId: string, fileId: string) => `${API_BASE}/moderation/reports/${reportId}/files/${fileId}`,
  ESCALATION: (reportId: string) => `${API_BASE}/moderation/reports/${reportId}/escalation`,
  ESCALATION_SENT: (reportId: string) => `${API_BASE}/moderation/reports/${reportId}/escalation/sent`,
};

export const CLINICAL = {
  TRIALS: `${API_BASE}/trials`,
  TRIAL_BY_ID: (id: string) => `${API_BASE}/trials/${id}`,
  TRIAL_GUIDES: (id: string) => `${API_BASE}/trials/${id}/guides`,
  TRIAL_RELATED: (id: string) => `${API_BASE}/trials/${id}/related`,
  TRIAL_REVIEWS: (id: string) => `${API_BASE}/trials/${id}/reviews`,
  SAVE_TRIAL: (id: string) => `${API_BASE}/trials/${id}/save`,
  INTEREST: (id: string) => `${API_BASE}/trials/${id}/interest`,
  SCREEN: (id: string) => `${API_BASE}/trials/${id}/screen`,
  REFER: (id: string) => `${API_BASE}/trials/${id}/refer`,
  REFERRALS_SENT: `${API_BASE}/referrals/sent`,
  REFERRALS_RECEIVED: `${API_BASE}/referrals/received`,
  REFERRAL_RESPOND: (id: string) => `${API_BASE}/referrals/${id}/respond`,
  REFERRAL_CONSENT: (id: string) => `${API_BASE}/referrals/${id}/consent`,
  ENROLL: (id: string) => `${API_BASE}/trials/${id}/enroll`,
  MANAGED_TRIALS: `${API_BASE}/trials/managed`,
  TRIAL_OVERVIEW: `${API_BASE}/trials/overview`,
  TRIAL_STATUS: (id: string) => `${API_BASE}/trials/${id}/status`,
  OBSERVATIONS: `${API_BASE}/clinical-observations/`,
  RECENT_OBSERVATIONS: `${API_BASE}/clinical-observations/recent`,
  ALERTS: `${API_BASE}/alerts/trials`,
  ALERT_BY_ID: (id: string) => `${API_BASE}/alerts/trials/${id}`,
};

export const AI = {
  CONVERSATIONS: `${API_BASE}/ai/conversations`,
  CONVERSATION: (id: string) => `${API_BASE}/ai/conversations/${id}`,
  MESSAGES: (id: string) => `${API_BASE}/ai/conversations/${id}/messages`,
  FEEDBACK: (messageId: string) => `${API_BASE}/ai/messages/${messageId}/feedback`,
};

export const SURVEYS = {
  LIST: `${API_BASE}/surveys/`,
  BY_ID: (id: string) => `${API_BASE}/surveys/${id}`,
  SUBMIT: (id: string) => `${API_BASE}/surveys/${id}/responses`,
  COMPLETED: `${API_BASE}/surveys/completed`,
  COMPLETED_BY_ID: (id: string) => `${API_BASE}/surveys/completed/${id}`,
  ASSIGNED: `${API_BASE}/surveys/assigned`,
  MANAGE: `${API_BASE}/surveys/manage`,
  CREATE: `${API_BASE}/surveys/`,
  STATUS: (id: string) => `${API_BASE}/surveys/${id}/status`,
  DRAFT: (id: string) => `${API_BASE}/surveys/${id}/draft`,
  ASSIGN: (id: string) => `${API_BASE}/surveys/${id}/assign`,
  ANALYTICS: (id: string) => `${API_BASE}/surveys/${id}/analytics`,
};

export const COMMUNITY = {
  LIST: `${API_BASE}/community/`,
  FEED: `${API_BASE}/community/feed`,
  NEWS: `${API_BASE}/community/news`,
  GET: (id: string) => `${API_BASE}/community/${id}`,
  POSTS: (communityId: string) => `${API_BASE}/community/${communityId}/posts`,
  POST_DETAILS: (communityId: string, postId: string) => `${API_BASE}/community/${communityId}/posts/${postId}`,
  LIKE_POST: (communityId: string, postId: string) => `${API_BASE}/community/${communityId}/posts/${postId}/like`,
  UNLIKE_POST: (communityId: string, postId: string) => `${API_BASE}/community/${communityId}/posts/${postId}/unlike`,
  REPLIES: (communityId: string, postId: string) => `${API_BASE}/community/${communityId}/posts/${postId}/replies`,
  FOLLOW: (communityId: string, postId: string) => `${API_BASE}/community/${communityId}/posts/${postId}/follow`,
  FILE: (communityId: string, postId: string, fileId: string) => `${API_BASE}/community/${communityId}/posts/${postId}/files/${fileId}`,
  PEOPLE_TO_MENTION: (communityId: string) => `${API_BASE}/community/${communityId}/people-to-mention`,
  LIKE_REPLY: (communityId: string, replyId: string) => `${API_BASE}/community/${communityId}/replies/${replyId}/like`,
  UNLIKE_REPLY: (communityId: string, replyId: string) => `${API_BASE}/community/${communityId}/replies/${replyId}/unlike`,
  DELETE_POST: (communityId: string, postId: string) => `${API_BASE}/community/${communityId}/posts/${postId}`,
  REPLY: (communityId: string, replyId: string) => `${API_BASE}/community/${communityId}/replies/${replyId}`,
};

// Communities with their own page, members and admins
export const COMMUNITY_SPACES = {
  LIST: `${API_BASE}/community/spaces`,
  GET: (slug: string) => `${API_BASE}/community/spaces/${slug}`,
  JOIN: (slug: string) => `${API_BASE}/community/spaces/${slug}/join`,
  MEMBERS: (slug: string) => `${API_BASE}/community/spaces/${slug}/members`,
  MEMBER: (slug: string, userId: string) => `${API_BASE}/community/spaces/${slug}/members/${userId}`,
  REQUESTS: (slug: string) => `${API_BASE}/community/spaces/${slug}/requests`,
  REQUEST: (slug: string, userId: string) => `${API_BASE}/community/spaces/${slug}/requests/${userId}`,
  INVITE: (slug: string) => `${API_BASE}/community/spaces/${slug}/invite`,
  PICTURE: (slug: string, picture: 'logo' | 'banner') => `${API_BASE}/community/spaces/${slug}/${picture}`,
  COMMITTEES: (slug: string) => `${API_BASE}/community/spaces/${slug}/committees`,
  GROUPS: (slug: string) => `${API_BASE}/community/spaces/${slug}/groups`,
  FINISH: (slug: string) => `${API_BASE}/community/spaces/${slug}/finish`,
  JOINT: (slug: string) => `${API_BASE}/community/spaces/${slug}/joint`,
  JOINT_INVITATIONS: (slug: string) => `${API_BASE}/community/spaces/${slug}/joint-invitations`,
  PARTNERS: (slug: string) => `${API_BASE}/community/spaces/${slug}/partners`,
  CLOSED_COMMITTEES: (slug: string) => `${API_BASE}/community/spaces/${slug}/closed-committees`,
  CLOSE: (slug: string) => `${API_BASE}/community/spaces/${slug}/close`,
  WAITING_POSTS: (slug: string) => `${API_BASE}/community/spaces/${slug}/waiting-posts`,
  PIN: (slug: string, postId: string) => `${API_BASE}/community/spaces/${slug}/posts/${postId}/pin`,
  REPORTS: (slug: string) => `${API_BASE}/community/spaces/${slug}/reports`,
};

// Asking for a community, and what the VOCHE admins do with it
export const COMMUNITY_HOSTING = {
  MINE: `${API_BASE}/community/hosting/mine`,
  ALL: `${API_BASE}/community/hosting`,
  DECISION: (requestId: string) => `${API_BASE}/community/hosting/requests/${requestId}/decision`,
  COMMUNITY: (slug: string) => `${API_BASE}/community/hosting/communities/${slug}`,
  OPEN: (slug: string) => `${API_BASE}/community/hosting/communities/${slug}/open`,
};

export const COMMUNITY_SHARES = {
  LIST: `${API_BASE}/community/shares`,
  SHARE: (shareId: string) => `${API_BASE}/community/shares/${shareId}`,
  ITEM: (kind: string, id: string) => `${API_BASE}/community/shares/${kind}/${id}`,
};

export const ORGANIZATIONS = {
  LIST: `${API_BASE}/organizations`,
  DETAILS: (id: string) => `${API_BASE}/organizations/${id}`,
  JOIN: (id: string) => `${API_BASE}/organizations/${id}/join`,
  REQUESTS: (id: string) => `${API_BASE}/organizations/${id}/requests`,
  DECIDE: (orgId: string, userId: string) => `${API_BASE}/organizations/${orgId}/members/${userId}/decide`,
  WORKING_GROUPS: `${API_BASE}/organizations/working-groups`,
  WG_DETAILS: (id: string) => `${API_BASE}/organizations/working-groups/${id}`,
  WG_JOIN: (id: string) => `${API_BASE}/organizations/working-groups/${id}/join`,
  WG_REQUESTS: (id: string) => `${API_BASE}/organizations/working-groups/${id}/requests`,
  WG_DECIDE: (groupId: string, userId: string) => `${API_BASE}/organizations/working-groups/${groupId}/members/${userId}/decide`,
};

// The staff area: the main bodies and who works for them
export const STAFF = {
  LOGIN: `${API_BASE}/staff/login`,
  CHECK_CODE: `${API_BASE}/staff/login/code`,
  CHOOSE_PASSWORD: `${API_BASE}/staff/login/password`,
  LOGOUT: `${API_BASE}/staff/logout`,
  ME: `${API_BASE}/staff/me`,
  PEOPLE: `${API_BASE}/staff/people`,
  PERSON: (id: string) => `${API_BASE}/staff/people/${id}`,
  NEW_CODE: (id: string) => `${API_BASE}/staff/people/${id}/code`,
  BODY: (orgId: string) => `${API_BASE}/staff/bodies/${orgId}`,
  DIRECTORY: `${API_BASE}/staff/directory`,
  DETAILS: (id: string) => `${API_BASE}/staff/directory/${id}`,
  DEPARTMENTS: `${API_BASE}/staff/departments`,
  DEPARTMENT: (id: string) => `${API_BASE}/staff/departments/${id}`,
  AGREEMENTS: `${API_BASE}/staff/agreements`,
  AGREEMENT: (id: string) => `${API_BASE}/staff/agreements/${id}`,
  SIGN_AGREEMENT: (id: string) => `${API_BASE}/staff/agreements/${id}/sign`,
  DECIDE_AGREEMENT: (id: string) => `${API_BASE}/staff/agreements/${id}/decision`,
  AGREEMENT_PDF: (id: string) => `${API_BASE}/staff/agreements/${id}/pdf`,
  TASKS: `${API_BASE}/staff/tasks`,
  TASK: (id: string) => `${API_BASE}/staff/tasks/${id}`,
  TASK_STATUS: (id: string) => `${API_BASE}/staff/tasks/${id}/status`,
  TASK_DECISION: (id: string) => `${API_BASE}/staff/tasks/${id}/decision`,
  TASK_COMMENTS: (id: string) => `${API_BASE}/staff/tasks/${id}/comments`,
  CHECK_IN: `${API_BASE}/staff/tasks/checkin`,
  CHECKINS: (orgId: string) => `${API_BASE}/staff/bodies/${orgId}/checkins`,
  ONBOARDING: `${API_BASE}/staff/onboarding`,
  CHECKLIST: (staffId: string) => `${API_BASE}/staff/onboarding/${staffId}`,
  CHECKLIST_STEP: (staffId: string, stepId: string) => `${API_BASE}/staff/onboarding/${staffId}/steps/${stepId}`,
  STEPS: `${API_BASE}/staff/onboarding/steps`,
  STEP: (id: string) => `${API_BASE}/staff/onboarding/steps/${id}`,
  LEAVING: `${API_BASE}/staff/leaving`,
  LAST_DAY: (staffId: string) => `${API_BASE}/staff/leaving/${staffId}/last-day`,
  LEAVING_STEP: (staffId: string, step: string) => `${API_BASE}/staff/leaving/${staffId}/steps/${step}`,
  HANDOVER: (staffId: string) => `${API_BASE}/staff/leaving/${staffId}/handover`,
  SURVEY: (staffId: string) => `${API_BASE}/staff/leaving/${staffId}/survey`,
  ALUMNI_CHOICE: (staffId: string) => `${API_BASE}/staff/leaving/${staffId}/alumni`,
  CERTIFICATE: (staffId: string) => `${API_BASE}/staff/leaving/${staffId}/certificate`,
  ALUMNI: `${API_BASE}/staff/alumni`,
  NEWS: `${API_BASE}/staff/news`,
  NEWS_POST: (id: string) => `${API_BASE}/staff/news/${id}`,
  NEWS_SEEN: `${API_BASE}/staff/news/seen`,
  LINKS: `${API_BASE}/staff/links`,
  LINK: (id: string) => `${API_BASE}/staff/links/${id}`,
  BOARD: `${API_BASE}/staff/board`,
  BOARD_SEEN: `${API_BASE}/staff/board/seen`,
  BOARD_ITEM: (id: string) => `${API_BASE}/staff/board/${id}`,
  POLLS: `${API_BASE}/staff/polls`,
  POLL: (id: string) => `${API_BASE}/staff/polls/${id}`,
  POLL_ANSWERS: (id: string) => `${API_BASE}/staff/polls/${id}/answers`,
  POLL_RESULTS: (id: string) => `${API_BASE}/staff/polls/${id}/results`,
  CLOSE_POLL: (id: string) => `${API_BASE}/staff/polls/${id}/close`,
  LEARNING: `${API_BASE}/staff/learning`,
  LEARNING_RECORD: (id: string) => `${API_BASE}/staff/learning/${id}`,
  CALENDAR: `${API_BASE}/staff/calendar`,
  CALENDAR_ENTRY: (id: string) => `${API_BASE}/staff/calendar/${id}`,
  MEETINGS: `${API_BASE}/staff/meetings`,
  MEETING: (id: string) => `${API_BASE}/staff/meetings/${id}`,
  MEETING_PEOPLE: `${API_BASE}/staff/meetings/people`,
  MEETING_ITEMS: (id: string) => `${API_BASE}/staff/meetings/${id}/items`,
  MEETING_ITEM: (id: string, taskId: string) => `${API_BASE}/staff/meetings/${id}/items/${taskId}`,
  PROJECTS: `${API_BASE}/staff/projects`,
  PROJECT: (id: string) => `${API_BASE}/staff/projects/${id}`,
  PROJECT_PEOPLE: `${API_BASE}/staff/projects/people`,
  PROJECT_UPDATES: (id: string) => `${API_BASE}/staff/projects/${id}/updates`,
  PROJECT_TASKS: (id: string) => `${API_BASE}/staff/projects/${id}/tasks`,
  PROJECT_TASK: (id: string, taskId: string) => `${API_BASE}/staff/projects/${id}/tasks/${taskId}`,
  FUNDING: `${API_BASE}/staff/fundraising`,
  FUNDING_CALL: (id: string) => `${API_BASE}/staff/fundraising/${id}`,
  FUNDING_STAGE: (id: string) => `${API_BASE}/staff/fundraising/${id}/stage`,
  IMPORT: `${API_BASE}/staff/import`,
  CHECK_IMPORT: `${API_BASE}/staff/import/check`,
  EMAILS: `${API_BASE}/staff/emails`,
  TEST_EMAIL: `${API_BASE}/staff/emails/test`,
  DASHBOARD: `${API_BASE}/staff/dashboard`,
  DASHBOARD_EXPORT: `${API_BASE}/staff/dashboard/export`,
};

/** The home page of a member */
export const HOME = {
  FEED: `${API_BASE}/home/feed`,
  CALENDAR: `${API_BASE}/home/calendar`,
  CALENDAR_LINK: `${API_BASE}/home/calendar-link`,
  CALENDAR_FILE: (key: string) => `${API_BASE}/home/calendar/${key}.ics`,
};

export const EVENTS = {
  LIST: `${API_BASE}/events/`,
  DETAILS: (id: string) => `${API_BASE}/events/${id}`,
  REGISTER: (id: string) => `${API_BASE}/events/${id}/register`,
  MY_EVENTS: `${API_BASE}/users/me/events`,
  // Suggestions (POST to LIST) and their approval
  MY_SUGGESTIONS: `${API_BASE}/events/my-suggestions`,
  PENDING: `${API_BASE}/events/pending`,
  APPROVAL: (id: string) => `${API_BASE}/events/${id}/approval`,
  CANCEL: (id: string) => `${API_BASE}/events/${id}/cancel`,
  RECORDING: (id: string) => `${API_BASE}/events/${id}/recording`,
  SLIDES: (id: string) => `${API_BASE}/events/${id}/slides`,
  REGISTRATIONS: (id: string) => `${API_BASE}/events/${id}/registrations`,
  CALENDAR_FILE: (id: string) => `${API_BASE}/events/${id}/calendar.ics`,
};

export const RESOURCES = {
  LIST: `${API_BASE}/resources/`,
  DETAILS: (id: string) => `${API_BASE}/resources/${id}`,
  RATE: (id: string) => `${API_BASE}/resources/${id}/rating`,
  PROGRESS: (id: string) => `${API_BASE}/resources/${id}/progress`,
  DOWNLOAD: (id: string) => `${API_BASE}/resources/${id}/download`,
  FILE: (id: string) => `${API_BASE}/resources/${id}/file`,
  // Submissions and their approval
  CAN_SUBMIT: `${API_BASE}/resources/can-submit`,
  SUBMIT: `${API_BASE}/resources/submit`,
  MINE: `${API_BASE}/resources/mine`,
  PENDING: `${API_BASE}/resources/pending`,
  APPROVAL: (id: string) => `${API_BASE}/resources/${id}/approval`,
  TAKE_OUT: (id: string) => `${API_BASE}/resources/${id}/take-out`,
  PUT_BACK: (id: string) => `${API_BASE}/resources/${id}/put-back`,
  TAKEN_OUT: `${API_BASE}/resources/taken-out`,
};

export const TOPICS = {
  LIST: `${API_BASE}/topics`,
  BY_SLUG: (slug: string) => `${API_BASE}/topics/${slug}`,
  FOLLOW: (id: string) => `${API_BASE}/topics/${id}/follow`,
  ALL: `${API_BASE}/topics/admin/all`,
  ONE: (id: string) => `${API_BASE}/topics/${id}`,
  LINKS: (id: string) => `${API_BASE}/topics/${id}/links`,
  LINK: (id: string, blockType: string, blockId: string) => `${API_BASE}/topics/${id}/links/${blockType}/${blockId}`,
};

export const GUIDES = {
  LIST: `${API_BASE}/guides`,
  BY_SLUG: (slug: string) => `${API_BASE}/guides/${encodeURIComponent(slug)}`,
  ALL: `${API_BASE}/guides/admin/all`,
  REVIEWERS: `${API_BASE}/guides/admin/reviewers`,
  ONE: (id: string) => `${API_BASE}/guides/${id}`,
};

export const SYSTEM = {
  HEALTH: `${API_BASE}/health`,
  STATS: `${API_BASE}/system/stats`,
  FEEDBACK: `${API_BASE}/system/feedback`,
  FEEDBACK_LOCK: `${API_BASE}/system/feedback/lock`,
  ADMIN_OVERVIEW: `${API_BASE}/system/admin/overview`,
  AUDIT_LOGS: `${API_BASE}/system/audit-logs`,
  AUDIT_EXPORT: `${API_BASE}/system/audit-logs/export`,
  BACKUPS: `${API_BASE}/system/backups`,
};
