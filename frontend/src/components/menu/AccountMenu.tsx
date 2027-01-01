import { Link, useLocation } from 'react-router-dom';
import { ChevronDown, LogOut } from 'lucide-react';
import type { User } from '../../types/db';
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuGroup, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger,
} from '../ui/dropdownmenu';
import { PersonCard, UserPicture } from './PersonCard';
import { isHere, type MenuLink } from './siteMenu';

const ITEM = 'min-h-10 cursor-pointer gap-3 font-medium focus:bg-primary-color/10 focus:text-primary-color';

/** Your own pages and the places where you work. On phones and tablets this is part of the one menu. */
export default function AccountMenu({ user, mine, work, onSignOut }: {
  user: User; mine: MenuLink[]; work: MenuLink[]; onSignOut: () => void;
}) {
  const { pathname } = useLocation();
  const rows = (links: MenuLink[]) => links.map(link => (
    <DropdownMenuItem key={link.path} asChild className={ITEM}>
      <Link to={link.path} aria-current={isHere(link, pathname) ? 'page' : undefined}>
        <link.icon className="h-4 w-4 opacity-70" aria-hidden="true" /> {link.label}
      </Link>
    </DropdownMenuItem>
  ));

  return (
    <DropdownMenu modal={false}>
      <DropdownMenuTrigger
        aria-label={`Your account, ${user.display_name}`}
        className="hidden h-11 cursor-pointer items-center gap-2 rounded-full pl-1 pr-2 transition-colors hover:bg-primary-color/10 data-[state=open]:bg-primary-color/10 lg:flex"
      >
        <UserPicture user={user} className="h-9 w-9" />
        <span className="hidden max-w-32 truncate text-sm font-medium xl:block">{user.display_name}</span>
        <ChevronDown size={16} className="text-muted-foreground" aria-hidden="true" />
      </DropdownMenuTrigger>

      <DropdownMenuContent align="end" sideOffset={10} className="w-64 p-2">
        <DropdownMenuLabel className="px-3 py-2 font-normal"><PersonCard user={user} /></DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuGroup>{rows(mine)}</DropdownMenuGroup>
        {work.length > 0 && (
          <>
            <DropdownMenuSeparator />
            <DropdownMenuGroup aria-label="Work">
              <DropdownMenuLabel className="px-3 pb-1 pt-1.5 text-xs font-medium text-muted-foreground">Work</DropdownMenuLabel>
              {rows(work)}
            </DropdownMenuGroup>
          </>
        )}
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={onSignOut} className={`${ITEM} text-destructive focus:bg-destructive/10 focus:text-destructive`}>
          <LogOut className="h-4 w-4" aria-hidden="true" /> Sign out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
