import type { User } from '../../types/db';
import { accountLabel } from '../../utils/userTypes';
import { Avatar, AvatarFallback, AvatarImage } from '../ui/avatar';

const initialsOf = (name?: string | null) =>
  name ? name.split(' ').map(word => word[0]).join('').substring(0, 2).toUpperCase() : 'U';

function pictureOf(avatar?: string | null) {
  if (!avatar) return undefined;
  if (avatar.startsWith('http')) return avatar;
  const base = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '');
  return `${base}${avatar.startsWith('/') ? '' : '/'}${avatar}`;
}

export function UserPicture({ user, className }: { user: User; className?: string }) {
  return (
    <Avatar className={className}>
      <AvatarImage src={pictureOf(user.avatar)} alt="" />
      <AvatarFallback className="bg-primary-color/10 text-xs font-semibold text-primary-color">{initialsOf(user.display_name)}</AvatarFallback>
    </Avatar>
  );
}

/** Who is signed in, at the top of the account menu and of the phone menu. */
export function PersonCard({ user }: { user: User }) {
  return (
    <div className="flex items-center gap-3">
      <UserPicture user={user} className="h-11 w-11" />
      <div className="min-w-0">
        <p className="break-words text-sm font-semibold leading-snug">{user.display_name}</p>
        <p className="text-xs text-muted-foreground">{accountLabel(user)}</p>
      </div>
    </div>
  );
}
