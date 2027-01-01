import { formatDay } from './date';
import type { GuideCard } from '../types/blocks';

/** The two things worth knowing about a guide before opening it. */
export function guideTags({ reading_time_mins, last_reviewed_at, trust_label }: GuideCard): string[] {
  // "Reviewed" is only for a guide a verified health worker stands behind: those have a trust label
  const checked = trust_label ? 'Reviewed' : 'Updated';
  return [
    reading_time_mins ? `${reading_time_mins} min read` : '',
    last_reviewed_at ? `${checked} ${formatDay(last_reviewed_at)}` : '',
  ].filter(Boolean);
}
