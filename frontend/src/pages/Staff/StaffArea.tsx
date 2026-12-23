import type { ReactNode } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Navigate, useNavigate, useSearchParams } from 'react-router-dom';
import { Building2, Loader2, Lock, LogOut, Users } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { PageHeader } from '../../components/ui/PageHeader';
import { useAuthContext } from '../../contexts/AuthContext';
import { staffSession } from '../../lib/staffSession';
import { isAdmin } from '../../utils/userTypes';
import { staffService } from '../../services/staffService';
import StaffBodies from './StaffBodies';
import StaffPeople from './StaffPeople';
import { myRoleText, STAFF_KEY } from './staffRoles';

type TabId = 'bodies' | 'people';

const TABS: { id: TabId; label: string; icon: ReactNode }[] = [
  { id: 'bodies', label: 'Bodies', icon: <Building2 size={16} /> },
  { id: 'people', label: 'People and access', icon: <Users size={16} /> },
];

function useStaffSignOut() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  return async () => {
    try {
      await staffService.signOut();
    } catch {
      // Signed out in this browser all the same
    }
    navigate('/staff/login', { replace: true });
    queryClient.removeQueries({ queryKey: STAFF_KEY });
  };
}

/** The staff area at /staff. The server decides who gets in: people with a staff login, and VOCHE admins. */
export default function StaffArea() {
  const { user, isLoading } = useAuthContext();
  const [params, setParams] = useSearchParams();
  const signOut = useStaffSignOut();
  const mayAsk = !!staffSession.get() || isAdmin(user);
  const me = useQuery({ queryKey: [...STAFF_KEY, 'me'], queryFn: staffService.me, enabled: mayAsk, retry: false });

  if ((!mayAsk && !isLoading) || (me.error as { status?: number } | null)?.status === 401) return <Navigate to="/staff/login" replace />;
  if (!mayAsk || me.isLoading) {
    return (
      <div className="min-h-[50vh] flex items-center justify-center" aria-busy="true">
        <Loader2 className="animate-spin text-primary-color" size={32} />
      </div>
    );
  }
  if (!me.data) return <NotAllowed error={me.error} onRetry={() => me.refetch()} />;

  const tab: TabId = params.get('tab') === 'people' ? 'people' : 'bodies';

  return (
    <div className="container mx-auto p-4 md:p-8 max-w-6xl animate-in fade-in duration-500">
      <PageHeader
        title="Staff area"
        description={me.data.sees_all_bodies
          ? 'The bodies that run VOCHE together, and the people who work for them.'
          : 'Your body on VOCHE, and the people you work with.'}
        badgeText={myRoleText(me.data)}
        action={me.data.staff_login && (
          <div className="space-y-2 md:text-right">
            <p className="text-sm text-white/90 break-all">{me.data.full_name}<br />{me.data.email}</p>
            <Button variant="outline" size="sm" onClick={signOut} className="bg-transparent text-white border-white/40 hover:bg-white/10 hover:text-white">
              <LogOut /> Sign out
            </Button>
          </div>
        )}
      />

      <div className="flex flex-wrap gap-2" role="tablist" aria-label="Staff area sections">
        {TABS.map(t => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            onClick={() => setParams(t.id === 'bodies' ? {} : { tab: t.id }, { replace: true })}
            className={`flex items-center gap-2 whitespace-nowrap rounded-full px-4 py-2 min-h-11 md:min-h-0 text-sm font-medium border transition-colors cursor-pointer ${
              tab === t.id
                ? 'bg-primary-color text-primary-foreground border-primary-color shadow-sm'
                : 'border-[hsl(var(--border))] text-muted-foreground hover:text-foreground hover:bg-muted/40'
            }`}
          >
            {t.icon}
            {t.label}
          </button>
        ))}
      </div>

      <div className="mt-6" role="tabpanel">
        {tab === 'bodies'
          ? <StaffBodies bodies={me.data.bodies} onShowPeople={orgId => setParams({ tab: 'people', body: orgId })} />
          : <StaffPeople me={me.data} />}
      </div>
    </div>
  );
}

function NotAllowed({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const signOut = useStaffSignOut();
  const { status, message } = (error ?? {}) as { status?: number; message?: string };
  const refused = status === 403;

  return (
    <div className="container mx-auto p-4 md:p-8 max-w-xl min-h-[50vh] flex items-center">
      <Card className="p-8 text-center space-y-4 w-full">
        <div className="mx-auto w-12 h-12 rounded-full bg-primary-color/10 text-primary-color flex items-center justify-center">
          <Lock size={22} />
        </div>
        <h1 className="text-2xl font-semibold">{refused ? 'Your access is off' : 'The staff area could not load'}</h1>
        <p className="text-muted-foreground break-words">
          {refused && typeof message === 'string' ? message : 'Check your connection and try again.'}
        </p>
        <div className="flex flex-wrap justify-center gap-3 pt-2">
          {!refused && <Button onClick={onRetry}>Try again</Button>}
          {staffSession.get() && <Button variant="outline" onClick={signOut}>Sign out</Button>}
        </div>
      </Card>
    </div>
  );
}
