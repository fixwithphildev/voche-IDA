import { useEffect, useRef, useState, type ChangeEvent, type KeyboardEvent } from 'react';
import { AtSign } from 'lucide-react';
import { usePeopleToMention } from '../../hooks/useCommunity';
import type { Mentions } from '../../hooks/useMentions';
import type { PersonToMention } from '../../services/communityService';
import { cn } from '../../lib/utils';
import { Textarea, type TextareaProps } from '../ui/textarea';
import { VerifiedHcpBadge } from './ModerationBadges';

/** The name someone is writing after an "@", just before the cursor. Names have spaces, so up to three words. */
function nameBeforeCursor(text: string, cursor: number, picked: PersonToMention[]) {
  const found = /(?:^|[\s(])@((?:[^\s@]{1,40}(?: [^\s@]{0,40}){0,2})?)$/.exec(text.slice(0, cursor));
  if (!found) return null;
  const search = found[1];
  if (picked.some(p => search === p.display_name || search.startsWith(`${p.display_name} `))) return null; // that name is complete
  return { search, start: cursor - search.length - 1 };
}

/** A text field where "@" opens a list of people to mention. Works as a normal one when there is nobody to mention. */
export function MentionTextarea({ communityId, postId, value, onChange, mentions, className, ...props }: Omit<TextareaProps, 'value' | 'onChange' | 'id'> & {
  id: string;
  communityId: string;
  /** The discussion they reply in. Who already wrote there comes first */
  postId?: string;
  value: string;
  onChange: (text: string) => void;
  mentions: Mentions;
}) {
  const field = useRef<HTMLTextAreaElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const [used, setUsed] = useState(false);
  const [cursor, setCursor] = useState(0);
  const [active, setActive] = useState(0);
  const [closedAt, setClosedAt] = useState<number | null>(null); // Escape closes the list for this "@"
  const [moveTo, setMoveTo] = useState<number | null>(null);

  const typing = used ? nameBeforeCursor(value, cursor, mentions.picked) : null;
  const open = typing && typing.start !== closedAt ? typing : null;
  const search = open?.search ?? '';
  const { data = [] } = usePeopleToMention(communityId, postId, search, used);
  const people = open ? data.filter(p => p.display_name.toLowerCase().includes(search.trim().toLowerCase())) : [];
  const chosen = people[Math.min(active, people.length - 1)];
  const anyone = usePeopleToMention(communityId, postId, '', used).data?.length;

  useEffect(() => setActive(0), [search, open?.start]);
  useEffect(() => {
    if (people.length) list.current?.scrollIntoView({ block: 'nearest' });
  }, [people.length > 0]);
  useEffect(() => {
    if (chosen) document.getElementById(`${props.id}-${chosen.user_id}`)?.scrollIntoView({ block: 'nearest' });
  }, [chosen?.user_id]);
  useEffect(() => { // Escape closes the list, and not the dialog around it: that one listens on the document
    if (!people.length || !open) return;
    const { start } = open;
    const onEscape = (e: globalThis.KeyboardEvent) => {
      if (e.key !== 'Escape' || document.activeElement !== field.current) return;
      e.stopPropagation();
      setClosedAt(start);
    };
    window.addEventListener('keydown', onEscape, true);
    return () => window.removeEventListener('keydown', onEscape, true);
  }, [people.length > 0, open?.start]);
  useEffect(() => { // after the new text is in the field
    if (moveTo === null) return;
    field.current?.focus();
    field.current?.setSelectionRange(moveTo, moveTo);
    setCursor(moveTo);
    setMoveTo(null);
  }, [moveTo]);

  const pick = (person: PersonToMention) => {
    if (!open) return;
    const before = `${value.slice(0, open.start)}@${person.display_name} `;
    mentions.pick(person);
    onChange(before + value.slice(cursor).replace(/^ /, ''));
    setMoveTo(before.length);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (!people.length || e.nativeEvent.isComposing) return;
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      setActive((Math.min(active, people.length - 1) + (e.key === 'ArrowDown' ? 1 : people.length - 1)) % people.length);
    } else if ((e.key === 'Enter' || e.key === 'Tab') && !e.shiftKey) {
      pick(chosen);
    } else return;
    e.preventDefault();
  };

  return (
    <div className="space-y-2">
      <Textarea
        {...props} ref={field} value={value} className={className}
        aria-autocomplete="list" aria-controls={people.length ? `${props.id}-people` : undefined}
        aria-activedescendant={chosen ? `${props.id}-${chosen.user_id}` : undefined} aria-describedby={anyone ? `${props.id}-hint` : undefined}
        onFocus={() => setUsed(true)}
        onChange={(e: ChangeEvent<HTMLTextAreaElement>) => {
          setUsed(true);
          setCursor(e.target.selectionStart);
          if (closedAt !== null && e.target.value[closedAt] !== '@') setClosedAt(null);
          onChange(e.target.value);
        }}
        onSelect={e => setCursor(e.currentTarget.selectionStart)}
        onKeyDown={onKeyDown}
      />
      {people.length > 0 && (
        <ul ref={list} id={`${props.id}-people`} role="listbox" aria-label="People to mention" className="max-h-56 overflow-y-auto rounded-lg border border-border bg-popover p-1 text-popover-foreground shadow-md">
          {people.map(person => (
            <li
              key={person.user_id} id={`${props.id}-${person.user_id}`} role="option" aria-selected={person === chosen}
              className={cn('flex min-h-11 cursor-pointer flex-wrap items-center gap-x-2 rounded-md px-3 py-2 text-sm', person === chosen && 'bg-muted font-semibold')}
              onMouseDown={e => e.preventDefault()} // the cursor stays in the text
              onClick={() => pick(person)}
            >
              <span className="min-w-0 break-words">{person.display_name}</span>
              <VerifiedHcpBadge show={person.is_verified_hcp} />
            </li>
          ))}
        </ul>
      )}
      {!!anyone && (
        <p id={`${props.id}-hint`} className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <AtSign size={14} className="shrink-0" aria-hidden="true" />Write @ and a name to mention someone. They get a notification, if they allow it.
        </p>
      )}
      <span role="status" className="sr-only">
        {people.length > 0 && `${people.length === 1 ? '1 person' : `${people.length} people`} to mention. Use the arrow keys and Enter to choose.`}
      </span>
    </div>
  );
}
