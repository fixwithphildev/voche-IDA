import { useQuery } from '@tanstack/react-query';
import { Navigate, useSearchParams } from 'react-router-dom';
import { BadgeCheck, BookOpen, Flag, Handshake, History, Loader2, Shapes, ShieldAlert, UsersRound } from 'lucide-react';
import WorkArea, { type WorkSection } from '../../components/WorkArea';
import { useAuthContext } from '../../contexts/AuthContext';
import { adminService } from '../../services/adminService';
import AuditPanel from './AuditPanel';
import CommunitiesPanel from './CommunitiesPanel';
import GuidesPanel from './GuidesPanel';
import ModerationPanel from './ModerationPanel';
import ReportsPanel from './ReportsPanel';
import RequestsPanel from './RequestsPanel';
import TopicsPanel from './TopicsPanel';
import VerificationQueue from './VerificationQueue';

type TabId = 'moderation' | 'requests' | 'verifications' | 'reports' | 'communities' | 'topics' | 'guides' | 'audit';

const GROUPS: { label: string; sections: (WorkSection<TabId> & { adminOnly?: boolean })[] }[] = [
  {
    label: 'To check',
    sections: [
      { id: 'moderation', label: 'Moderation queue', icon: ShieldAlert, text: 'What the filter stopped, and what members want to publish or share.' },
      { id: 'reports', label: 'Reports', icon: Flag, text: 'What members reported, and what was passed on to others.' },
      { id: 'requests', label: 'Requests and fair pay', icon: Handshake, text: 'Requests that need the Security check before others see them, and whether they pay fairly.' },
      { id: 'verifications', label: 'Verifications', icon: BadgeCheck, text: 'Health workers and organisations who want to show that they are who they say.' },
    ],
  },
  {
    label: 'VOCHE',
    sections: [
      { id: 'communities', label: 'Communities', icon: UsersRound, text: 'Who asks for a community, and the communities there are.', adminOnly: true },
      { id: 'topics', label: 'Topics', icon: Shapes, text: 'The pages about one condition or theme, and what belongs to each of them.', adminOnly: true },
      { id: 'guides', label: 'Guides', icon: BookOpen, text: 'Plain-language reading about trials and health.', adminOnly: true },
      { id: 'audit', label: 'Audit logs', icon: History, text: 'Who did what and when, and whether everything works.' },
    ],
  },
];

// Links from before the portal had five tabs
const OLD_TABS: Record<string, { tab: TabId; view?: string }> = {
  licences: { tab: 'verifications' },
  approvals: { tab: 'moderation', view: 'approvals' },
  system: { tab: 'audit' },
};

/** The admin portal at /admin, for the VOCHE Team: Security and admins. Admins can also ban accounts,
 * export the audit log, decide about new communities, and write topics and guides. */
export default function AdminDashboard() {
  const { user, isAuthenticated, isLoading } = useAuthContext();
  const [params] = useSearchParams();
  const isAdmin = user?.platform_role === 'admin';
  const isTeam = isAdmin || user?.platform_role === 'security';

  const overview = useQuery({
    queryKey: ['admin', 'overview'],
    queryFn: adminService.getOverview,
    enabled: isTeam,
    // The counts also refresh after every decision and when coming back to this tab
    refetchInterval: 10 * 60_000,
    refetchOnWindowFocus: 'always',
  });

  if (isLoading) {
    return (
      <div className="min-h-[50vh] flex items-center justify-center" aria-busy="true">
        <Loader2 className="animate-spin text-primary-color" size={32} />
      </div>
    );
  }
  if (!isAuthenticated) return <Navigate to="/login" replace />;
  if (!isTeam) return <Navigate to="/403" replace />;

  const asked = params.get('tab');
  const old = asked ? OLD_TABS[asked] : undefined;
  if (old) {
    return <Navigate to={`/admin?tab=${old.tab}${old.view ? `&view=${old.view}` : ''}`} replace />;
  }
  const queues = overview.data?.queues;
  const counts: Partial<Record<TabId, number>> = queues ? {
    moderation: queues.open_flags + queues.pending_posts + queues.pending_resources + queues.pending_events + queues.pending_shares
      + queues.pending_profiles,
    requests: queues.pending_requests,
    verifications: queues.pending_verifications,
    reports: queues.open_member_reports,
    ...(isAdmin && { communities: queues.pending_communities }),
  } : {};
  const urgent: Partial<Record<TabId, number>> = queues ? {
    moderation: queues.critical_flags,
    reports: queues.critical_member_reports,
  } : {};
  const groups = GROUPS.map(group => ({
    label: group.label,
    sections: group.sections.filter(t => isAdmin || !t.adminOnly).map(({ adminOnly: _, ...t }) => ({
      ...t, count: counts[t.id], urgent: !!urgent[t.id], countText: urgent[t.id] ? `waiting, ${urgent[t.id]} urgent` : 'waiting',
    })),
  }));
  const tab: TabId = groups.flatMap(g => g.sections).find(t => t.id === asked)?.id ?? 'moderation';

  return (
    <WorkArea name="Admin portal" address="/admin" groups={groups} current={tab}>
      {tab === 'moderation' && (
        <ModerationPanel
          flags={queues?.open_flags}
          postCount={queues?.pending_posts}
          resourceCount={queues?.pending_resources}
          eventCount={queues?.pending_events}
          shareCount={queues?.pending_shares}
          profileCount={queues?.pending_profiles}
        />
      )}
      {tab === 'requests' && <RequestsPanel waiting={queues?.pending_requests} />}
      {tab === 'verifications' && <VerificationQueue />}
      {tab === 'reports' && (
        <ReportsPanel memberReports={queues?.open_member_reports} escalationsWaiting={queues?.escalations_waiting} />
      )}
      {tab === 'communities' && <CommunitiesPanel />}
      {tab === 'topics' && <TopicsPanel />}
      {tab === 'guides' && <GuidesPanel />}
      {tab === 'audit' && <AuditPanel overview={overview.data} loading={overview.isLoading} isAdmin={isAdmin} />}
    </WorkArea>
  );
}
