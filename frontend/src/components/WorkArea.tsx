import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import * as Dialog from '@radix-ui/react-dialog';
import { Menu, X, type LucideIcon } from 'lucide-react';
import { usePageTitle } from '../utils/pageTitle';
import { Button } from './ui/button';

export interface WorkSection<Id extends string = string> {
  id: Id;
  label: string;
  /** One line under the title of the section. */
  text: string;
  icon: LucideIcon;
  count?: number;
  /** What the number means, for screen readers: "3 waiting for you". */
  countText?: string;
  urgent?: boolean;
}

export interface WorkGroup<Id extends string = string> {
  label?: string;
  sections: WorkSection<Id>[];
}

/** A place where people work, at one address: the staff area and the admin portal. One side menu in groups, which is behind a button on phones. */
export default function WorkArea({ name, address, groups, current, person, children }: {
  name: string; address: string; groups: WorkGroup[]; current: string;
  /** Who is signed in, under the menu. */
  person?: ReactNode;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const sections = groups.flatMap(g => g.sections);
  const section = sections.find(s => s.id === current) ?? sections[0];
  const elsewhere = sections.reduce((sum, s) => sum + (s.id === section.id ? 0 : s.count ?? 0), 0);
  usePageTitle(`${section.label}, ${name}`);

  // A section opens at its top, like a page
  const shown = useRef(section.id);
  useEffect(() => {
    if (shown.current !== section.id) window.scrollTo({ top: 0 });
    shown.current = section.id;
  }, [section.id]);

  // In a long menu the section that is open is never out of sight
  const list = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const box = list.current?.getBoundingClientRect();
    const here = list.current?.querySelector('[aria-current="page"]')?.getBoundingClientRect();
    if (!box || !here) return;
    if (here.top < box.top) list.current!.scrollTop -= box.top - here.top + 32;
    else if (here.bottom > box.bottom) list.current!.scrollTop += here.bottom - box.bottom + 32;
  }, [section.id]);

  const menu = (
    <nav aria-label={name} className="space-y-5">
      {groups.filter(g => g.sections.length > 0).map((group, i) => (
        <div key={group.label ?? i} role="group" aria-label={group.label}>
          {group.label && <p className="px-3 pb-1.5 text-sm font-medium text-muted-foreground" aria-hidden="true">{group.label}</p>}
          <ul className="space-y-0.5">
            {group.sections.map(s => {
              const here = s.id === section.id;
              return (
                <li key={s.id}>
                  <Link
                    to={`${address}?tab=${s.id}`} onClick={() => setOpen(false)} aria-current={here ? 'page' : undefined}
                    className={`flex min-h-11 items-center gap-3 rounded-lg px-3 py-1.5 text-[15px] font-medium transition-colors lg:min-h-9 lg:py-1 ${
                      here ? 'bg-primary-color/10 text-primary-color' : 'text-foreground/80 hover:bg-muted hover:text-foreground'}`}
                  >
                    <s.icon size={18} className="shrink-0" aria-hidden="true" />
                    <span className="min-w-0 break-words">{s.label}</span>
                    <Count section={s} />
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
  const signedIn = person && <div className="shrink-0 border-t border-border px-3 pt-3">{person}</div>;

  return (
    <div className="animate-in fade-in items-start gap-8 duration-500 lg:grid lg:grid-cols-[232px_minmax(0,1fr)] xl:gap-10">
      {/* Who is signed in stays in sight when the list is longer than the screen */}
      <div className="-ml-3 hidden max-h-[calc(100vh-6rem)] flex-col lg:sticky lg:top-20 lg:flex">
        <div ref={list} className="min-h-0 overflow-y-auto pb-4 pr-1 [scrollbar-color:hsl(var(--border))_transparent] [scrollbar-width:thin]">{menu}</div>
        {signedIn}
      </div>

      <Dialog.Root open={open} onOpenChange={setOpen}>
        <Dialog.Trigger asChild>
          <Button variant="outline" className="mb-6 h-12 w-full justify-start gap-3 px-4 text-base lg:hidden [&_svg]:size-5">
            <Menu aria-hidden="true" /> {name} menu
            {elsewhere > 0 && <Count section={{ count: elsewhere, countText: 'in other sections' }} />}
          </Button>
        </Dialog.Trigger>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/50 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=open]:fade-in-0 data-[state=closed]:fade-out-0" />
          <Dialog.Content
            aria-describedby={undefined}
            className="fixed inset-y-0 left-0 z-50 w-[88vw] max-w-sm overflow-y-auto border-r border-border bg-card p-4 text-card-foreground shadow-xl data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=open]:fade-in-0 data-[state=closed]:fade-out-0"
          >
            <div className="mb-3 flex items-center justify-between pl-3">
              <Dialog.Title className="text-lg font-semibold">{name}</Dialog.Title>
              <Dialog.Close asChild>
                <Button variant="ghost" size="icon" aria-label="Close menu" className="rounded-full [&_svg]:size-6"><X aria-hidden="true" /></Button>
              </Dialog.Close>
            </div>
            <div className="space-y-5">{menu}{signedIn}</div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      <div className="min-w-0">
        <div className="mb-6 space-y-1.5">
          <h1 className="text-2xl font-semibold tracking-tight md:text-3xl">{section.label}</h1>
          <p className="max-w-3xl text-muted-foreground">{section.text}</p>
        </div>
        {children}
      </div>
    </div>
  );
}

function Count({ section: { count, countText = 'waiting', urgent } }: { section: Pick<WorkSection, 'count' | 'countText' | 'urgent'> }) {
  if (!count) return null;
  return (
    <span className={`ml-auto inline-flex h-5 min-w-5 shrink-0 items-center justify-center rounded-full px-1.5 text-xs font-semibold ${urgent ? 'bg-red-700 text-white' : 'bg-primary-color text-primary-foreground'}`}>
      <span className="sr-only">, </span>{count}<span className="sr-only"> {countText}</span>
    </span>
  );
}
