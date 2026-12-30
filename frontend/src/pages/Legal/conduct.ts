/** The Code of Conduct members accept. When the rules change, change the version here and in
 * backend/app/core/conduct.py: everyone is asked again. */
export const CONDUCT_VERSION = '2026-12-27';
export const CONDUCT_UPDATED = '30 December 2026';

/** The short version, shown when someone is asked to accept it. The page has the whole text. */
export const CONDUCT_IN_SHORT = [
  'Be kind and respectful to everyone.',
  "Share your experience, but don't give medical advice unless you are qualified.",
  "Protect privacy: yours, and other people's.",
  'Be honest about who you are and who you work for.',
  'No advertising, spam or false claims.',
];

/** Sent when the server refuses something because the Code of Conduct isn't accepted yet. */
export const CONDUCT_REQUIRED_EVENT = 'voche:conduct-required';
