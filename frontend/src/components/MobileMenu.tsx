import { useEffect, useState, type ReactNode } from 'react';
import { Link, useLocation } from 'react-router-dom';
import * as Dialog from '@radix-ui/react-dialog';
import { Building2, LogOut, Menu, Moon, Sun, X } from 'lucide-react';
import type { User } from '../types/db';
import { useTheme } from '../contexts/ThemeContext';
import { PersonCard } from './menu/PersonCard';
import { isGroup, isHere, SITE_MENU, type MenuLink } from './menu/siteMenu';
import { Button } from './ui/button';

const ROW = 'flex min-h-11 w-full cursor-pointer items-center gap-3.5 rounded-lg px-3 text-base font-medium transition-colors';
const QUIET = 'text-foreground hover:bg-primary-color/10';

/** The one menu on phones and tablets: the site, your own pages and your work places together. */
export default function MobileMenu({ user, mine, work, hasStaffLogin, onSignOut }: {
  user: User | null; mine: MenuLink[]; work: MenuLink[]; hasStaffLogin: boolean; onSignOut: () => void;
}) {
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  const { theme, toggleTheme } = useTheme();
  const close = () => setOpen(false);

  // Turning a tablet sideways can bring the full bar back while the panel is open
  useEffect(() => {
    const wide = window.matchMedia('(min-width: 1024px)');
    const onChange = () => wide.matches && setOpen(false);
    wide.addEventListener('change', onChange);
    return () => wide.removeEventListener('change', onChange);
  }, []);

  const row = (link: MenuLink) => {
    const here = isHere(link, pathname);
    return (
      <li key={link.path}>
        <Link to={link.path} onClick={close} aria-current={here ? 'page' : undefined} className={`${ROW} ${here ? 'bg-primary-color/10 text-primary-color' : QUIET}`}>
          <link.icon size={20} aria-hidden="true" /> {link.label}
        </Link>
      </li>
    );
  };

  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Trigger asChild>
        <Button variant="ghost" size="icon" aria-label="Open menu" className="-mr-2 shrink-0 rounded-full lg:hidden [&_svg]:size-6">
          <Menu size={24} aria-hidden="true" />
        </Button>
      </Dialog.Trigger>

      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/50 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=open]:fade-in-0 data-[state=closed]:fade-out-0" />
        <Dialog.Content
          aria-describedby={undefined}
          className="fixed inset-y-0 right-0 z-50 flex w-[88vw] max-w-sm flex-col gap-4 overflow-y-auto border-l border-border bg-card p-4 text-card-foreground shadow-xl data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=open]:fade-in-0 data-[state=closed]:fade-out-0"
        >
          <div className="flex items-center justify-between gap-3 pl-3">
            <Dialog.Title className={user ? 'sr-only' : 'text-lg font-semibold'}>Menu</Dialog.Title>
            {user && <PersonCard user={user} />}
            <Dialog.Close asChild>
              <Button variant="ghost" size="icon" aria-label="Close menu" className="shrink-0 rounded-full [&_svg]:size-6">
                <X size={22} aria-hidden="true" />
              </Button>
            </Dialog.Close>
          </div>

          {!user && (
            <div className="grid grid-cols-2 gap-3">
              <Button asChild><Link to="/signup" onClick={close}>Join VOCHE</Link></Button>
              <Button asChild variant="outline"><Link to="/sign-in" onClick={close}>Sign in</Link></Button>
            </div>
          )}

          <nav aria-label="Main menu" className="space-y-3">
            {/* The pages without a group are the first ones, so that each group stays together under its name */}
            <ul>{SITE_MENU.filter(entry => !isGroup(entry)).map(entry => row(entry as MenuLink))}</ul>
            {SITE_MENU.filter(isGroup).map(group => <Part key={group.label} title={group.label}>{group.links.map(row)}</Part>)}
            {mine.length > 0 && <Part title="Your account">{mine.map(row)}</Part>}
            {work.length > 0 && <Part title="Work">{work.map(row)}</Part>}
          </nav>

          <div className="border-t border-border pt-3">
            {!user && hasStaffLogin && (
              <Link to="/staff" onClick={close} className={`${ROW} ${QUIET}`}><Building2 size={20} aria-hidden="true" /> Staff area</Link>
            )}
            <button type="button" onClick={toggleTheme} className={`${ROW} ${QUIET} md:hidden`}>
              {theme === 'dark' ? <Sun size={20} aria-hidden="true" /> : <Moon size={20} aria-hidden="true" />}
              {theme === 'dark' ? 'Light mode' : 'Dark mode'}
            </button>
            {user && (
              <button type="button" onClick={() => { close(); onSignOut(); }} className={`${ROW} text-destructive hover:bg-destructive/10`}>
                <LogOut size={20} aria-hidden="true" /> Sign out
              </button>
            )}
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div role="group" aria-label={title}>
      <p className="px-3 pb-1 pt-1 text-sm font-medium text-muted-foreground" aria-hidden="true">{title}</p>
      <ul>{children}</ul>
    </div>
  );
}
