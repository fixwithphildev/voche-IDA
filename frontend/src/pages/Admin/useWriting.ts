import { useEffect, useRef, useState } from 'react';

/** What someone was writing when they went to another section. Only here, until they close the page. */
const kept = new Map<string, unknown>();

/** The text of a form that is kept until it is saved. The key says whose text it is, and of what. */
export function useWriting<T>(key: string, start: () => T) {
  const [first] = useState(start);
  const [draft, setDraft] = useState<T>(() => (kept.get(key) as T | undefined) ?? first);
  const written = JSON.stringify(draft) !== JSON.stringify(first);
  const done = useRef(false);

  useEffect(() => {
    if (done.current) return;
    if (written) kept.set(key, draft); else kept.delete(key);
  }, [key, draft, written]);
  useEffect(() => {
    const warn = (e: BeforeUnloadEvent) => { if (written && !done.current) e.preventDefault(); };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [written]);

  return {
    draft, written,
    change: (some: Partial<T>) => setDraft(now => ({ ...now, ...some })),
    /** Saved or thrown away */
    finish: () => { done.current = true; kept.delete(key); },
  };
}

/** What was typed, a moment after the typing stops. */
export function useSearch(typed: string) {
  const [search, setSearch] = useState('');
  useEffect(() => {
    const timer = setTimeout(() => setSearch(typed.trim()), 350);
    return () => clearTimeout(timer);
  }, [typed]);
  return search;
}
