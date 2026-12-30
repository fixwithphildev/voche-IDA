import { formatDay } from './date';
import type { GuideCard } from '../types/blocks';

/** The two things worth knowing about a guide before opening it. */
export function guideTags({ reading_time_mins, last_reviewed_at }: GuideCard): string[] {
  return [
    reading_time_mins ? `${reading_time_mins} min read` : '',
    last_reviewed_at ? `Reviewed ${formatDay(last_reviewed_at)}` : '',
  ].filter(Boolean);
}
