import { Link, useLocation, useNavigate } from 'react-router-dom';
import { ArrowLeft, Bell, ChevronDown, MessageSquare, Moon, Sun, type LucideIcon } from 'lucide-react';
import { toast } from 'sonner';
import { useAuth } from '../contexts/AuthContext';
import { useTheme } from '../contexts/ThemeContext';
import { useUnreadMessages } from '../hooks/useMessaging';
import { useNotificationFeed } from '../hooks/useNotifications';
import { staffSession } from '../lib/staffSession';
import AccountMenu from './menu/AccountMenu';
import { accountLinks, isGroup, isHere, SITE_MENU, workPlaceOf, type MenuGroup } from './menu/siteMenu';
import MobileMenu from './MobileMenu';
import { Button } from './ui/button';
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from './ui/dropdownmenu';
import { VocheLogo } from './ui/VocheLogo';

/**
 * The bar at the top of every page. What is in the menus is in menu/siteMenu.ts.
 * In the staff area and the admin portal the site's menu makes room for the side menu of that place.
 */
export default function Navigation() {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const { isAuthenticated, user: account, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const { data: feed } = useNotificationFeed();
  const { data: messages } = useUnreadMessages();

  const user = isAuthenticated && account ? account : null;
  const hasStaffLogin = !!staffSession.get();
  const links = user ? accountLinks(user, hasStaffLogin) : { mine: [], work: [] };
  const workPlace = workPlaceOf(pathname);

  const signOut = () => {
    logout();
    toast.success('See you later!');
    navigate('/');
  };

  return (
    <header className="sticky top-0 z-50 border-b border-border bg-background/95 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-[1280px] items-center gap-2 px-4 md:px-8">
        {workPlace ? (
          <>
            <Link to="/" className="hidden shrink-0 rounded-lg md:block"><VocheLogo className="-ml-1.5 w-32" /></Link>
            <Link to="/" aria-label="Back to VOCHE" className="-ml-2 flex h-11 w-11 shrink-0 items-center justify-center rounded-full hover:bg-primary-color/10 md:hidden">
              <ArrowLeft size={22} aria-hidden="true" />
            </Link>
            <p className="truncate text-base font-semibold md:ml-2 md:border-l md:border-border md:pl-4">{workPlace}</p>
          </>
        ) : (
          <>
            <Link to="/" className="shrink-0 rounded-lg"><VocheLogo className="-ml-1.5 w-[120px] sm:w-32" /></Link>
            <nav aria-label="Main menu" className="ml-2 hidden lg:block xl:ml-6">
              <ul className="flex items-center gap-0.5 xl:gap-1">
                {SITE_MENU.map(entry => (
                  <li key={entry.label}>
                    {isGroup(entry) ? <OpensList group={entry} pathname={pathname} /> : (
                      <Link to={entry.path} aria-current={isHere(entry, pathname) ? 'page' : undefined} className={tabClass(isHere(entry, pathname))}>
                        {entry.label}
                      </Link>
                    )}
                  </li>
                ))}
              </ul>
            </nav>
          </>
        )}

        <div className="ml-auto flex items-center gap-0.5 sm:gap-1">
          {workPlace && (
            <Button asChild variant="ghost" size="sm" className="hidden md:inline-flex"><Link to="/"><ArrowLeft /> Back to VOCHE</Link></Button>
          )}
          <button
            type="button" onClick={toggleTheme} aria-label={theme === 'dark' ? 'Light mode' : 'Dark mode'} title={theme === 'dark' ? 'Light mode' : 'Dark mode'}
            className={`${ICON} ${workPlace ? 'flex' : 'hidden md:flex'}`}
          >
            {theme === 'dark' ? <Sun size={20} aria-hidden="true" /> : <Moon size={20} aria-hidden="true" />}
          </button>
          {user && (
            <>
              <WithCount to="/messages" label="Messages" icon={MessageSquare} count={messages?.unread ?? 0} here={pathname === '/messages'} />
              <WithCount to="/notifications" label="Notifications" icon={Bell} count={feed?.unread_count ?? 0} here={pathname === '/notifications'} />
              <AccountMenu user={user} {...links} onSignOut={signOut} />
            </>
          )}
          {!user && !workPlace && (
            <>
              {hasStaffLogin && <Button asChild variant="ghost" className="hidden px-3 md:inline-flex xl:px-4"><Link to="/staff">Staff area</Link></Button>}
              <Button asChild variant="ghost" className="hidden px-3 sm:inline-flex xl:px-4"><Link to="/sign-in">Sign in</Link></Button>
              <Button asChild className="px-3 xl:px-4"><Link to="/signup">Join VOCHE</Link></Button>
            </>
          )}
          {!workPlace && <MobileMenu user={user} {...links} hasStaffLogin={hasStaffLogin} onSignOut={signOut} />}
        </div>
      </div>
    </header>
  );
}

const ICON = 'relative h-11 w-11 shrink-0 cursor-pointer items-center justify-center rounded-full transition-colors hover:bg-primary-color/10 hover:text-primary-color';

const tabClass = (here: boolean) =>
  `flex h-10 cursor-pointer items-center gap-1 rounded-lg px-2.5 text-[15px] font-medium transition-colors xl:px-3.5 ${
    here ? 'bg-primary-color/10 text-primary-color' : 'text-foreground/80 hover:bg-primary-color/10 hover:text-primary-color data-[state=open]:bg-primary-color/10 data-[state=open]:text-primary-color'
  }`;

/** One name in the bar that opens a short list, each page with a line about what it is for. */
function OpensList({ group, pathname }: { group: MenuGroup; pathname: string }) {
  return (
    <DropdownMenu modal={false}>
      <DropdownMenuTrigger className={tabClass(group.links.some(link => isHere(link, pathname)))}>
        {group.label} <ChevronDown size={16} className="opacity-70" aria-hidden="true" />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" sideOffset={10} className="w-80 p-2">
        {group.links.map(link => {
          const here = isHere(link, pathname);
          return (
            <DropdownMenuItem key={link.path} asChild className="cursor-pointer items-start gap-3 p-3 focus:bg-primary-color/10 focus:text-foreground">
              <Link to={link.path} aria-current={here ? 'page' : undefined}>
                <link.icon size={20} className="mt-0.5 shrink-0 text-primary-color" aria-hidden="true" />
                <span>
                  <span className={`block font-semibold ${here ? 'text-primary-color' : ''}`}>{link.label}</span>
                  <span className="block text-sm text-muted-foreground">{link.text}</span>
                </span>
              </Link>
            </DropdownMenuItem>
          );
        })}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function WithCount({ to, label, icon: Icon, count, here }: { to: string; label: string; icon: LucideIcon; count: number; here: boolean }) {
  return (
    <Link
      to={to} title={label} aria-label={count > 0 ? `${label}, ${count} unread` : label} aria-current={here ? 'page' : undefined}
      className={`flex ${ICON} ${here ? 'bg-primary-color/10 text-primary-color' : ''}`}
    >
      <Icon size={20} aria-hidden="true" />
      {count > 0 && (
        <span className="absolute right-0 top-0 flex h-[18px] min-w-[18px] items-center justify-center rounded-full bg-primary-color px-1 text-[11px] font-semibold text-primary-foreground">
          {count > 99 ? '99+' : count}
        </span>
      )}
    </Link>
  );
}
