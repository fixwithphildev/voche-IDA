import { useEffect, useState } from 'react';
import { Search } from 'lucide-react';
import { Avatar, AvatarFallback, AvatarImage } from '../ui/avatar';
import { Button } from '../ui/button';
import { Card } from '../ui/card';
import { Input } from '../ui/input';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../ui/select';
import { Skeleton } from '../ui/skeleton';
import { useAuthContext } from '../../contexts/AuthContext';
import { useChangeRole, useEndMute, useRemoveMember, useSpaceMembers } from '../../hooks/useCommunitySpaces';
import type { Space, SpaceMember, SpaceRole } from '../../services/communitySpaceService';
import { pictureUrl } from '../../utils/pictureUrl';
import { ConfirmDialog } from './ConfirmDialog';
import { GuestLastDay } from './GuestLastDay';
import { VerifiedHcpBadge } from './ModerationBadges';
import { count } from '../../utils/count';
import { dayText, ROLES } from './spaceInfo';
import { WarnOrMute } from './WarnOrMute';

export const initials = (name: string) => name.split(/\s+/).map(part => part[0]).join('').slice(0, 2).toUpperCase();

/** Who is in the community. Its admins change roles and take people out here, and its moderators warn and mute. */
export function SpaceMembers({ space }: { space: Space }) {
  const { user } = useAuthContext();
  const [typed, setTyped] = useState('');
  const [query, setQuery] = useState({ search: '', page: 1 });
  const [removing, setRemoving] = useState<SpaceMember | null>(null);
  const [warning, setWarning] = useState<SpaceMember | null>(null);
  const [guest, setGuest] = useState<SpaceMember | null>(null);
  const { data, isLoading, error } = useSpaceMembers(space.slug, { search: query.search || undefined, page: query.page });
  const changeRole = useChangeRole(space.slug);
  const remove = useRemoveMember(space.slug);
  const endMute = useEndMute(space.slug);

  useEffect(() => {
    const timer = setTimeout(() => setQuery(old => (old.search === typed.trim() ? old : { search: typed.trim(), page: 1 })), 400);
    return () => clearTimeout(timer);
  }, [typed]);

  // An admin looks after guests, members and moderators. Only an owner looks after admins and owners.
  // In a committee, the admins of the community it is in can do that too (can_name_admins)
  const canChange = (member: SpaceMember) => space.can_manage && (space.can_name_admins || !['admin', 'owner'].includes(member.role));
  // The same rules as on the server. A guest doesn't write, so there is nothing to mute
  const canWarn = (member: SpaceMember) => space.can_moderate && member.user_id !== user?.id && member.role !== 'guest'
    && (member.role === 'member' || (member.role === 'moderator' ? space.can_manage : space.can_name_admins));
  const roles = (Object.keys(ROLES) as SpaceRole[]).filter(role => space.can_name_admins || !['admin', 'owner'].includes(role));

  return (
    <div className="space-y-4">
      <div className="relative max-w-md">
        <Search className="absolute left-3 top-3 h-4 w-4 text-muted-foreground" aria-hidden="true" />
        <Input aria-label="Search members by name" placeholder="Search by name" value={typed} onChange={e => setTyped(e.target.value)} className="pl-10" />
      </div>
      {space.can_manage && (
        <details className="text-sm text-muted-foreground">
          <summary className="cursor-pointer font-medium text-foreground">What each role can do</summary>
          <ul className="mt-2 space-y-1">
            {(Object.keys(ROLES) as SpaceRole[]).map(role => <li key={role}><strong className="text-foreground">{ROLES[role].label}:</strong> {ROLES[role].can}.</li>)}
          </ul>
        </details>
      )}
      {isLoading ? <Skeleton className="h-40 w-full rounded-xl" /> : error ? (
        <p role="alert" className="text-sm text-muted-foreground">The members could not be loaded. Please try again later.</p>
      ) : (
        <>
          <p role="status" className="text-sm text-muted-foreground">{count(data?.meta.total ?? 0, 'person', 'people')}{query.search && ` called "${query.search}"`}</p>
          <Card className="divide-y divide-border p-0">
            <ul className="divide-y divide-border">
              {data?.data.map(member => (
                <li key={member.user_id} className="flex flex-wrap items-center gap-3 p-4">
                  <Avatar><AvatarImage src={pictureUrl(member.avatar)} /><AvatarFallback className="bg-primary-muted text-xs font-bold text-primary">{initials(member.display_name)}</AvatarFallback></Avatar>
                  <div className="min-w-[140px] flex-1">
                    <p className="flex flex-wrap items-center gap-2 break-words font-medium">
                      {member.display_name}{member.user_id === user?.id && <span className="text-xs font-normal text-muted-foreground">(you)</span>}
                      <VerifiedHcpBadge show={member.is_verified_hcp} />
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {!canChange(member) && `${ROLES[member.role].label} · `}Joined {new Date(member.joined_at).toLocaleDateString()}
                      {member.guest_until && ` · Last day ${dayText(`${member.guest_until}T00:00`)}`}
                      {member.warnings > 0 && ` · Warned ${count(member.warnings, 'time')}`}
                    </p>
                    {member.muted_until && <p className="text-xs font-medium">Muted until {dayText(member.muted_until)}</p>}
                  </div>
                  {(canChange(member) || canWarn(member)) && (
                    <div className="flex flex-wrap items-center gap-2">
                      {canWarn(member) && <Button variant="outline" size="sm" className="cursor-pointer" aria-label={`Warn or mute ${member.display_name}`} onClick={() => setWarning(member)}>Warn or mute</Button>}
                      {canWarn(member) && member.muted_until && (
                        <Button variant="outline" size="sm" className="cursor-pointer" aria-label={`End the mute of ${member.display_name}`} disabled={endMute.isPending} onClick={() => endMute.mutate(member.user_id)}>End mute</Button>
                      )}
                      {canChange(member) && member.role === 'guest' && (
                        <Button variant="outline" size="sm" className="cursor-pointer" aria-label={`${member.guest_until ? 'Change' : 'Set'} the last day of ${member.display_name}`} onClick={() => setGuest(member)}>{member.guest_until ? 'Change last day' : 'Set last day'}</Button>
                      )}
                      {canChange(member) && <Select value={member.role} onValueChange={role => changeRole.mutate({ userId: member.user_id, role: role as SpaceRole })} disabled={changeRole.isPending}>
                        <SelectTrigger aria-label={`Role of ${member.display_name}`} className="w-[130px]"><SelectValue /></SelectTrigger>
                        <SelectContent>{roles.map(role => <SelectItem key={role} value={role}>{ROLES[role].label}</SelectItem>)}</SelectContent>
                      </Select>}
                      {canChange(member) && member.user_id !== user?.id && (
                        <Button variant="outline" size="sm" className="cursor-pointer" aria-label={`Remove ${member.display_name}`} onClick={() => setRemoving(member)}>Remove</Button>
                      )}
                    </div>
                  )}
                </li>
              ))}
            </ul>
          </Card>
          {(data?.meta.pages ?? 1) > 1 && (
            <div className="flex items-center justify-center gap-4">
              <Button variant="outline" className="cursor-pointer" disabled={query.page === 1} onClick={() => setQuery(old => ({ ...old, page: old.page - 1 }))}>Previous</Button>
              <span className="text-sm font-medium">Page {query.page} of {data?.meta.pages}</span>
              <Button variant="outline" className="cursor-pointer" disabled={query.page >= (data?.meta.pages ?? 1)} onClick={() => setQuery(old => ({ ...old, page: old.page + 1 }))}>Next</Button>
            </div>
          )}
        </>
      )}
      <WarnOrMute slug={space.slug} member={warning} onClose={() => setWarning(null)} />
      <GuestLastDay slug={space.slug} guest={guest} onClose={() => setGuest(null)} />
      <ConfirmDialog
        open={!!removing}
        title={`Remove ${removing?.display_name ?? ''}?`}
        text="They get a notification, and can only come back when an admin accepts them. What they wrote stays."
        yes="Yes, remove"
        pending={remove.isPending}
        onClose={() => setRemoving(null)}
        onYes={() => removing && remove.mutate(removing.user_id, { onSettled: () => setRemoving(null) })}
      />
    </div>
  );
}
