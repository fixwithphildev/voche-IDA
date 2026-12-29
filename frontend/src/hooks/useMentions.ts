import { useState } from 'react';
import type { PersonToMention } from '../services/communityService';

/** Who was picked from the list of MentionTextarea while writing. The server only tells those whose "@name" is still in the text. */
export function useMentions() {
  const [picked, setPicked] = useState<PersonToMention[]>([]);
  return {
    picked,
    pick: (person: PersonToMention) => setPicked(old => (old.some(p => p.user_id === person.user_id) ? old : [...old, person])),
    clear: () => setPicked([]),
    /** For the server: ten at most */
    idsIn: (text: string) => picked.filter(p => text.includes(`@${p.display_name}`)).map(p => p.user_id).slice(0, 10),
  };
}

export type Mentions = ReturnType<typeof useMentions>;
