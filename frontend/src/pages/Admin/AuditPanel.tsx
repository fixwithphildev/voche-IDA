import { useEffect, useState, type ReactNode } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import {
  Activity, AlertTriangle, Archive, Clock, Database, Download, History, Lock, Radio, Search, Server, Users,
} from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Checkbox } from '../../components/ui/checkbox';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import {
  adminService, type AdminOverview, type AuditCategory, type AuditFilters, type AuditLogEntry,
} from '../../services/adminService';
import { count } from '../../utils/count';
import { EmptyState, LoadingCards, Pager, ToneBadge } from './AdminParts';
import { formatBytes, formatDate, formatDuration, USER_TYPE_LABELS, type Tone } from './adminUtils';

const CATEGORIES: { id: AuditCategory | 'all'; label: string }[] = [
  { id: 'all', label: 'All' },
  { id: 'moderation', label: 'Moderation' },
  { id: 'request', label: 'Requests' },
  { id: 'verification', label: 'Verifications' },
  { id: 'resource', label: 'Resources' },
  { id: 'event', label: 'Events' },
  { id: 'file', label: 'Files opened' },
  { id: 'trial', label: 'Trials' },
  { id: 'topic', label: 'Topics' },
  { id: 'guide', label: 'Guides' },
  { id: 'organisation', label: 'Organisations' },
  { id: 'community', label: 'Communities' },
  { id: 'directory', label: 'People directory' },
  { id: 'survey', label: 'Surveys' },
  { id: 'account', label: 'Admin roles' },
  { id: 'staff', label: 'Staff area' },
  { id: 'system', label: 'Announcements and backups' },
  { id: 'audit', label: 'Exports' },
];

const ACTION_LABELS: Record<string, { label: string; tone: Tone }> = {
  'moderation.approve_content': { label: 'Approved reported content', tone: 'green' },
  'moderation.hide_content': { label: 'Hid content', tone: 'amber' },
  'moderation.delete_content': { label: 'Deleted content', tone: 'red' },
  'moderation.resolve_report': { label: 'Resolved a report', tone: 'green' },
  'moderation.warn_user': { label: 'Warned a member', tone: 'amber' },
  'moderation.suspend_user': { label: 'Suspended a member', tone: 'red' },
  'moderation.ban_user': { label: 'Banned a member', tone: 'red' },
  'moderation.escalation_set': { label: 'Tagged for escalation', tone: 'amber' },
  'moderation.escalation_removed': { label: 'Removed an escalation tag', tone: 'gray' },
  'moderation.escalation_sent': { label: 'Passed on an escalation', tone: 'green' },
  'moderation.post_edited': { label: "Edited a member's post", tone: 'amber' },
  'moderation.post_deleted': { label: "Deleted a member's post", tone: 'red' },
  'moderation.comment_edited': { label: "Edited a member's reply", tone: 'amber' },
  'moderation.comment_deleted': { label: "Deleted a member's reply", tone: 'red' },
  'verification.approved': { label: 'Approved a verification', tone: 'green' },
  'verification.rejected': { label: 'Rejected a verification', tone: 'red' },
  'verification.revoked': { label: 'Removed a verification', tone: 'red' },
  'request.approved': { label: 'Approved a Request', tone: 'green' },
  'request.changes_requested': { label: 'Asked for changes to a Request', tone: 'amber' },
  'request.rejected': { label: 'Rejected a Request', tone: 'red' },
  'request.answer_suggested': { label: 'Suggested an answer', tone: 'blue' },
  'resource.approved': { label: 'Published a resource', tone: 'green' },
  'resource.rejected': { label: 'Rejected a resource', tone: 'red' },
  'event.approved': { label: 'Published an event', tone: 'green' },
  'event.rejected': { label: 'Rejected an event', tone: 'red' },
  'topic.created': { label: 'Created a topic', tone: 'blue' },
  'topic.updated': { label: 'Edited a topic', tone: 'blue' },
  'topic.published': { label: 'Published a topic', tone: 'green' },
  'topic.hidden': { label: 'Hid a topic', tone: 'amber' },
  'topic.links_changed': { label: "Changed a topic's links", tone: 'blue' },
  'guide.created': { label: 'Created a guide', tone: 'blue' },
  'guide.updated': { label: 'Edited a guide', tone: 'blue' },
  'guide.published': { label: 'Published a guide', tone: 'green' },
  'guide.hidden': { label: 'Hid a guide', tone: 'amber' },
  'guide.trial_guides_changed': { label: "Changed a trial's guides", tone: 'blue' },
  'resource.published': { label: 'Published their own resource', tone: 'green' },
  'resource.changed': { label: 'Changed a resource', tone: 'blue' },
  'resource.taken_out': { label: 'Took a resource out', tone: 'red' },
  'resource.put_back': { label: 'Put a resource back', tone: 'green' },
  'event.published': { label: 'Published their own event', tone: 'green' },
  'event.changed': { label: 'Changed an event', tone: 'blue' },
  'event.cancelled': { label: 'Cancelled an event', tone: 'red' },
  'event.recording_added': { label: 'Added the recording of an event', tone: 'green' },
  'event.recording_changed': { label: 'Changed the recording of an event', tone: 'blue' },
  'event.recording_removed': { label: 'Removed the recording of an event', tone: 'red' },
  'event.slides_added': { label: 'Added the slides of an event', tone: 'green' },
  'event.slides_changed': { label: 'Replaced the slides of an event', tone: 'blue' },
  'event.slides_removed': { label: 'Removed the slides of an event', tone: 'red' },
  'organisation.member_decided': { label: "Decided an organisation's member", tone: 'blue' },
  'organisation.group_member_decided': { label: "Decided a working group's member", tone: 'blue' },
  'directory.approved': { label: 'Listed someone in the directory', tone: 'green' },
  'directory.refused': { label: 'Refused a directory profile', tone: 'red' },
  'directory.taken_out': { label: 'Took someone out of the directory', tone: 'red' },
  'community.request_accepted': { label: 'Let someone into a community', tone: 'green' },
  'community.request_declined': { label: 'Declined a request to join a community', tone: 'red' },
  'community.role_changed': { label: 'Changed a role in a community', tone: 'blue' },
  'community.guest_time_changed': { label: 'Changed the last day of a guest in a community', tone: 'blue' },
  'community.member_warned': { label: 'Warned someone in a community', tone: 'red' },
  'community.member_muted': { label: 'Muted someone in a community', tone: 'red' },
  'community.member_unmuted': { label: 'Ended the mute of someone in a community', tone: 'green' },
  'community.member_removed': { label: 'Removed someone from a community', tone: 'red' },
  'community.invite_created': { label: 'Made an invitation link for a community', tone: 'blue' },
  'community.invite_stopped': { label: 'Stopped an invitation link', tone: 'gray' },
  'community.settings_changed': { label: 'Changed the settings of a community', tone: 'blue' },
  'community.logo_changed': { label: 'Changed the logo of a community', tone: 'blue' },
  'community.logo_removed': { label: 'Removed the logo of a community', tone: 'gray' },
  'community.banner_changed': { label: 'Changed the banner of a community', tone: 'blue' },
  'community.banner_removed': { label: 'Removed the banner of a community', tone: 'gray' },
  'community.committee_created': { label: 'Made a committee', tone: 'green' },
  'community.committee_closed': { label: 'Closed a committee', tone: 'red' },
  'community.committee_reopened': { label: 'Opened a committee again', tone: 'green' },
  'community.group_created': { label: 'Made a working group', tone: 'green' },
  'community.group_finished': { label: 'Finished a working group', tone: 'blue' },
  'community.group_resumed': { label: 'Went on with a finished working group', tone: 'blue' },
  'community.group_closed': { label: 'Closed a working group', tone: 'red' },
  'community.group_reopened': { label: 'Opened a working group again', tone: 'green' },
  'community.share_asked': { label: 'Asked to share something with others', tone: 'blue' },
  'community.shared': { label: 'Shared something with others', tone: 'green' },
  'community.share_accepted': { label: 'Accepted something shared by a community', tone: 'green' },
  'community.share_declined': { label: 'Did not accept something shared by a community', tone: 'red' },
  'community.share_taken_out': { label: 'Took out something shared by a community', tone: 'red' },
  'community.share_stopped': { label: 'Stopped sharing something', tone: 'gray' },
  'community.chat_message_deleted': { label: "Deleted someone's message in the chat of a community", tone: 'red' },
  'survey.created': { label: 'Created a survey', tone: 'blue' },
  'survey.status_changed': { label: "Changed a survey's status", tone: 'blue' },
  'survey.assigned': { label: 'Assigned a survey', tone: 'blue' },
  'account.made_admin': { label: 'Made an account admin', tone: 'red' },
  'staff.added': { label: 'Added someone to the staff list', tone: 'green' },
  'staff.imported': { label: 'Imported lists from before VOCHE', tone: 'amber' },
  'staff.role_changed': { label: "Changed someone's staff role", tone: 'amber' },
  'staff.switched_off': { label: 'Switched off staff access', tone: 'red' },
  'staff.switched_on': { label: 'Switched staff access back on', tone: 'green' },
  'staff.code_made': { label: 'Made a one-time code for staff', tone: 'amber' },
  'staff.password_chosen': { label: 'Chose a staff password', tone: 'gray' },
  'staff.login_blocked': { label: 'Blocked a staff login after wrong tries', tone: 'red' },
  'staff.body_edited': { label: "Edited a body's details", tone: 'blue' },
  'staff.details_changed': { label: "Changed someone's staff details", tone: 'blue' },
  'staff.department_added': { label: 'Added a department', tone: 'green' },
  'staff.department_changed': { label: 'Changed a department', tone: 'blue' },
  'staff.department_removed': { label: 'Removed a department', tone: 'red' },
  'staff.agreement_signed': { label: 'Signed their goals and learning agreement', tone: 'blue' },
  'staff.agreement_changes_asked': { label: 'Asked for changes in an agreement', tone: 'amber' },
  'staff.agreement_signed_by_lead': { label: 'Signed an agreement as the lead', tone: 'blue' },
  'staff.agreement_approved': { label: 'Approved an agreement as HR', tone: 'green' },
  'staff.task_assigned': { label: 'Gave someone a task', tone: 'blue' },
  'staff.task_date_changed': { label: "Changed the due date of someone's task", tone: 'blue' },
  'staff.task_removed': { label: "Removed someone's task", tone: 'red' },
  'staff.task_confirmed': { label: 'Confirmed that a task is done', tone: 'green' },
  'staff.task_sent_back': { label: 'Sent a task back as not done', tone: 'amber' },
  'staff.checkins_changed': { label: 'Changed how often a body checks in', tone: 'blue' },
  'staff.onboarding_started': { label: 'Started an onboarding checklist', tone: 'green' },
  'staff.onboarding_removed': { label: "Removed someone's onboarding checklist", tone: 'red' },
  'staff.onboarding_step_added': { label: 'Added an onboarding step', tone: 'green' },
  'staff.onboarding_step_changed': { label: 'Changed an onboarding step', tone: 'blue' },
  'staff.onboarding_step_removed': { label: 'Removed an onboarding step', tone: 'red' },
  'staff.access_ended': { label: 'Ended staff access after the last day', tone: 'gray' },
  'staff.access_given_back': { label: 'Gave staff access back: the last day changed', tone: 'green' },
  'staff.certificate_made': { label: 'Made a certificate for someone who leaves', tone: 'green' },
  'staff.alumni_changed': { label: 'Changed whether someone is in the alumni list', tone: 'blue' },
  'staff.news_posted': { label: 'Posted news for the staff', tone: 'green' },
  'staff.news_changed': { label: 'Changed news for the staff', tone: 'blue' },
  'staff.news_removed': { label: 'Removed news for the staff', tone: 'red' },
  'staff.link_added': { label: 'Added a link for the staff', tone: 'green' },
  'staff.link_changed': { label: 'Changed a link for the staff', tone: 'blue' },
  'staff.link_removed': { label: 'Removed a link for the staff', tone: 'red' },
  'staff.board_changed': { label: 'Changed who is on the board', tone: 'amber' },
  'staff.board_item_added': { label: 'Added something to the board room', tone: 'green' },
  'staff.board_item_changed': { label: 'Changed something in the board room', tone: 'blue' },
  'staff.board_item_removed': { label: 'Removed something from the board room', tone: 'red' },
  'staff.poll_started': { label: 'Started a poll for the staff', tone: 'green' },
  'staff.poll_closed': { label: 'Closed a poll for the staff', tone: 'blue' },
  'staff.poll_removed': { label: 'Removed a poll and its answers', tone: 'red' },
  'staff.learning_added': { label: 'Added something they learned', tone: 'green' },
  'staff.learning_changed': { label: 'Changed something they learned', tone: 'blue' },
  'staff.learning_removed': { label: 'Removed something they learned', tone: 'red' },
  'staff.calendar_added': { label: 'Added to the staff calendar', tone: 'green' },
  'staff.calendar_changed': { label: 'Changed the staff calendar', tone: 'blue' },
  'staff.calendar_removed': { label: 'Removed from the staff calendar', tone: 'red' },
  'staff.meeting_added': { label: 'Wrote meeting notes', tone: 'green' },
  'staff.meeting_changed': { label: 'Changed meeting notes', tone: 'blue' },
  'staff.meeting_removed': { label: 'Removed meeting notes', tone: 'red' },
  'staff.project_added': { label: 'Started a project', tone: 'green' },
  'staff.project_changed': { label: 'Changed a project', tone: 'blue' },
  'staff.project_updated': { label: 'Said how a project is going', tone: 'blue' },
  'staff.project_removed': { label: 'Removed a project', tone: 'red' },
  'staff.funding_added': { label: 'Added a call to the fundraising list', tone: 'green' },
  'staff.funding_changed': { label: 'Changed a call in the fundraising list', tone: 'blue' },
  'staff.funding_stage': { label: 'Changed the stage of a call in the fundraising list', tone: 'blue' },
  'staff.funding_removed': { label: 'Removed a call from the fundraising list', tone: 'red' },
  'staff.dashboard_exported': { label: 'Downloaded a file from the staff dashboard', tone: 'amber' },
  'file.opened': { label: 'Opened a private file', tone: 'blue' },
  'system.announcement_sent': { label: 'Sent an announcement', tone: 'blue' },
  'system.backup_made': { label: 'Made a backup', tone: 'blue' },
  'audit.exported': { label: 'Exported the audit log', tone: 'blue' },
  trial_status_changed: { label: "Changed a trial's status", tone: 'blue' },
  trial_manager_changed: { label: "Changed a trial's manager", tone: 'blue' },
  trial_sync_triggered: { label: 'Synced trials', tone: 'gray' },
  trial_consent_signed: { label: 'Signed a trial consent', tone: 'gray' },
  trial_self_enroll_started: { label: 'Started enrolling in a trial', tone: 'gray' },
};

const FILE_KINDS: Record<string, string> = {
  licence: 'a licence',
  verification_document: 'a verification document',
  resource_file: 'a resource waiting for review',
  request_answer_file: 'a file attached to an answer',
  chat_file: 'a file of a reported message',
};

const ROLE_LABELS: Record<string, string> = { admin: 'Admin', security: 'Security', staff: 'Staff' };

export default function AuditPanel({ overview, loading, isAdmin }: {
  overview?: AdminOverview; loading: boolean; isAdmin: boolean;
}) {
  return (
    <div className="space-y-8">
      <AuditLog isAdmin={isAdmin} />
      <section className="space-y-4" aria-labelledby="system-health">
        <h2 id="system-health" className="text-lg font-semibold flex items-center gap-2"><Server size={18} /> System health</h2>
        {loading || !overview ? <LoadingCards /> : <Overview overview={overview} isAdmin={isAdmin} />}
      </section>
    </div>
  );
}

function AuditLog({ isAdmin }: { isAdmin: boolean }) {
  const { handleError } = useErrorHandler();
  const [category, setCategory] = useState<AuditCategory | 'all'>('all');
  const [teamOnly, setTeamOnly] = useState(true);
  const [searchText, setSearchText] = useState('');
  const [search, setSearch] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [page, setPage] = useState(1);

  // Search once typing pauses
  useEffect(() => {
    const timer = window.setTimeout(() => { setSearch(searchText.trim()); setPage(1); }, 400);
    return () => window.clearTimeout(timer);
  }, [searchText]);

  const badDates = !!dateFrom && !!dateTo && dateFrom > dateTo;
  const filters: AuditFilters = {
    ...(category !== 'all' && { category }),
    ...(teamOnly && { team_only: true }),
    ...(search && { search }),
    ...(dateFrom && { date_from: dateFrom }),
    ...(dateTo && { date_to: dateTo }),
  };
  const logs = useQuery({
    queryKey: ['admin', 'audit', filters, page],
    queryFn: () => adminService.getAuditLogs({ ...filters, page, limit: 20 }),
    enabled: !badDates,
  });
  const exportLog = useMutation({
    mutationFn: () => adminService.exportAuditLogs(filters),
    onSuccess: () => toast.success('Export downloaded. It is recorded in the audit log.'),
    onError: (err) => handleError(err, 'Could not export the audit log.'),
  });
  const reset = (setter: (v: any) => void) => (value: any) => { setter(value); setPage(1); };

  return (
    <section className="space-y-4" aria-labelledby="audit-log">
      <div className="flex flex-wrap items-center gap-3">
        <h2 id="audit-log" className="text-lg font-semibold flex items-center gap-2"><History size={18} /> Audit log</h2>
        {isAdmin && (
          <Button size="sm" variant="outline" className="gap-1.5 ml-auto" onClick={() => exportLog.mutate()}
            disabled={exportLog.isPending || badDates}>
            <Download size={14} /> {exportLog.isPending ? 'Exporting...' : 'Export CSV'}
          </Button>
        )}
      </div>

      <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Kind of action">
        {CATEGORIES.map(c => (
          <button
            key={c.id}
            role="tab"
            aria-selected={category === c.id}
            onClick={() => reset(setCategory)(c.id)}
            className={`px-3 py-1 rounded-full text-xs font-medium border transition-colors cursor-pointer ${
              category === c.id ? 'bg-primary-color text-primary-foreground border-primary-color' : 'border-[hsl(var(--border))] text-muted-foreground hover:text-foreground'
            }`}
          >
            {c.label}
          </button>
        ))}
      </div>

      <div className="flex flex-wrap items-end gap-3">
        <div className="relative w-full sm:w-64">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <Input value={searchText} onChange={e => setSearchText(e.target.value)} placeholder="Search actions, notes, names"
            aria-label="Search the audit log" className="pl-8" maxLength={100} />
        </div>
        <div className="space-y-1">
          <Label htmlFor="audit-from" className="text-xs text-muted-foreground">From</Label>
          <Input id="audit-from" type="date" value={dateFrom} onChange={e => reset(setDateFrom)(e.target.value)} className="w-40" />
        </div>
        <div className="space-y-1">
          <Label htmlFor="audit-to" className="text-xs text-muted-foreground">To</Label>
          <Input id="audit-to" type="date" value={dateTo} onChange={e => reset(setDateTo)(e.target.value)} className="w-40" />
        </div>
        <label className="flex items-center gap-2 text-sm cursor-pointer pb-2">
          <Checkbox checked={teamOnly} onCheckedChange={v => reset(setTeamOnly)(v === true)} />
          VOCHE Team actions only
        </label>
        {logs.data && <span className="text-sm text-muted-foreground ml-auto pb-2">{logs.data.meta.total} entries</span>}
      </div>
      {badDates && <p className="text-sm text-destructive">The start date is after the end date.</p>}

      {logs.isLoading ? (
        <LoadingCards />
      ) : logs.isError ? (
        <EmptyState icon={<AlertTriangle size={22} />} title="Could not load the audit log" text="Check your connection and try again." />
      ) : (logs.data?.data.length ?? 0) === 0 ? (
        <EmptyState icon={<History size={22} />} title="No entries" text="Nothing matches these filters yet." />
      ) : (
        <Card className="divide-y divide-[hsl(var(--border))]">
          {logs.data!.data.map(entry => <AuditRow key={entry.log_id} entry={entry} />)}
        </Card>
      )}
      <Pager page={page} pages={logs.data?.meta.total_pages ?? 1} onChange={setPage} />
      {logs.data?.meta.retention && (
        <p className="text-xs text-muted-foreground flex items-start gap-1.5"><Lock size={12} className="mt-0.5 shrink-0" /> {logs.data.meta.retention}</p>
      )}
    </section>
  );
}

function text(value: unknown): string | null {
  return typeof value === 'string' && value.trim() ? value : null;
}

function AuditRow({ entry }: { entry: AuditLogEntry }) {
  const known = ACTION_LABELS[entry.action];
  const meta = (entry.metadata ?? {}) as Record<string, any>;
  const escalation = meta.escalation;
  const details = [
    text(meta.title) && `"${meta.title}"`,
    text(meta.added) && `Added: ${meta.added}`,
    text(meta.removed) && `Taken out: ${meta.removed}`,
    text(meta.community) && `Community: ${meta.community}`,
    text(meta.shared_with) && `"${meta.post ?? meta.event ?? meta.resource}" · Shared with: ${meta.shared_with}`,
    text(meta.request_title) && `"${meta.request_title}"`,
    text(meta.license_number) && `Licence ${meta.license_number}`,
    typeof meta.duration_hours === 'number' && count(meta.duration_hours, 'hour'),
    typeof escalation === 'string' && `Tag: ${escalation}`,
    escalation && typeof escalation === 'object' && `Tag: ${escalation.before ?? 'none'} → ${escalation.after ?? 'none'}`,
    text(meta.file) && `File: ${FILE_KINDS[meta.file] ?? meta.file}`,
    Array.isArray(meta.fields) && meta.fields.length > 0 && `Changed: ${meta.fields.map(f => String(f).replace(/_id$/, '').replace(/_/g, ' ')).join(', ')}`,
    text(meta.scope) && `To: ${meta.scope}${typeof meta.sent_count === 'number' ? ` (${count(meta.sent_count, 'person', 'people')})` : ''}`,
    typeof meta.rows === 'number' && count(meta.rows, 'row'),
    typeof meta.people === 'number' && count(meta.people, 'person', 'people'),
    text(meta.body) && `Body: ${meta.body}`,
    text(meta.department) && `Department: ${meta.department}`,
    text(meta.role) && `Role: ${meta.role}`,
    text(meta.from) && text(meta.to) && `${meta.from} → ${meta.to}`,
    meta.member_id && text(meta.decision) && `Decision: ${meta.decision}`,
    text(meta.reason) && `Reason: ${meta.reason}`,
    text(meta.note) && `Note: ${meta.note}`,
  ].filter(Boolean).join(' · ');
  const role = entry.actor_role ? ROLE_LABELS[entry.actor_role] : undefined;

  return (
    <div className="p-4 flex flex-wrap items-start gap-x-4 gap-y-1">
      <span className="text-xs text-muted-foreground w-36 shrink-0 pt-0.5">{formatDate(entry.created_at)}</span>
      <div className="flex-1 min-w-[200px] space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          {known ? <ToneBadge tone={known.tone}>{known.label}</ToneBadge> : <ToneBadge tone="gray">{entry.action}</ToneBadge>}
          <span className="text-sm">
            by <span className="font-medium">{entry.actor_name || (entry.user_id ? 'Deleted account' : 'System')}</span>
          </span>
          {role && <span className="text-xs rounded-full bg-primary-color/10 text-primary-color px-2 py-0.5 font-medium">{role}</span>}
          {entry.target_type && <span className="text-xs text-muted-foreground">on {entry.target_type.replace(/_/g, ' ')}</span>}
        </div>
        {details && <p className="text-sm text-muted-foreground break-words">{details}</p>}
      </div>
    </div>
  );
}

function Overview({ overview, isAdmin }: { overview: AdminOverview; isAdmin: boolean }) {
  const { health, users, activity } = overview;
  return (
    <div className="space-y-4">
      <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-4">
        <Stat
          icon={<Server size={18} />}
          label="Platform"
          value={health.status === 'operational' ? 'Operational' : 'Degraded'}
          tone={health.status === 'operational' ? 'green' : 'red'}
        />
        <Stat icon={<Database size={18} />} label="Database" value={capitalize(health.database)} tone={health.database === 'connected' ? 'green' : 'red'} />
        <Stat
          icon={<Radio size={18} />}
          label="Redis (live updates, logout)"
          value={capitalize(health.redis)}
          tone={health.redis === 'connected' ? 'green' : 'amber'}
        />
        <Stat
          icon={<Activity size={18} />}
          label="Open live connections"
          value={String(health.live_connections)}
          note={health.live_via_redis ? 'Shared with other servers through Redis' : 'This server only'}
        />
        <Stat icon={<Clock size={18} />} label="Running for" value={formatDuration(health.uptime_seconds)} />
        <Stat
          icon={<Users size={18} />}
          label="Members"
          value={String(users.total)}
          note={`${users.new_last_7_days} new in the last 7 days · ${users.suspended} suspended`}
        />
      </div>
      <Backups backups={overview.backups} isAdmin={isAdmin} />
      <div className="grid md:grid-cols-2 gap-4">
        <Card className="p-5">
          <p className="text-sm font-semibold mb-3">Members by role</p>
          <ul className="space-y-1.5 text-sm">
            {Object.entries(users.by_type).map(([type, total]) => (
              <li key={type} className="flex justify-between">
                <span className="text-muted-foreground">{USER_TYPE_LABELS[type] ?? type}</span>
                <span className="font-medium">{total}</span>
              </li>
            ))}
            <li className="flex justify-between border-t border-[hsl(var(--border))] pt-1.5 mt-1.5">
              <span className="text-muted-foreground">VOCHE Team (security / admin)</span>
              <span className="font-medium">{users.by_role.security} / {users.by_role.admin}</span>
            </li>
          </ul>
        </Card>
        <Card className="p-5">
          <p className="text-sm font-semibold mb-3">Last 7 days</p>
          <ul className="space-y-1.5 text-sm">
            <li className="flex justify-between"><span className="text-muted-foreground">Community posts</span><span className="font-medium">{activity.posts_last_7_days}</span></li>
            <li className="flex justify-between"><span className="text-muted-foreground">Moderation actions</span><span className="font-medium">{activity.moderation_actions_last_7_days}</span></li>
            <li className="flex justify-between"><span className="text-muted-foreground">New members</span><span className="font-medium">{users.new_last_7_days}</span></li>
          </ul>
        </Card>
      </div>
    </div>
  );
}

function Backups({ backups, isAdmin }: { backups: AdminOverview['backups']; isAdmin: boolean }) {
  const { handleError } = useErrorHandler();
  const queryClient = useQueryClient();
  const make = useMutation({
    mutationFn: adminService.makeBackup,
    onSuccess: () => toast.success('Backup made and checked'),
    onError: (err) => handleError(err, 'The backup failed.'),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['admin', 'overview'] }),
  });
  const { is_on, why_off, last_at, size_bytes, error, is_late } = backups;
  const [value, tone]: [string, Tone] = !is_on ? ['Switched off', 'amber']
    : error ? ['The last try failed', 'red']
      : !last_at ? ['No backup yet', 'amber']
        : is_late ? ['Too old', 'red'] : ['Working', 'green'];
  return (
    <Card className="p-5 flex flex-wrap items-center gap-x-6 gap-y-3">
      <div className="min-w-0 flex-1 basis-64 space-y-2">
        <p className="text-sm text-muted-foreground flex items-center gap-2"><Archive size={18} /> Backups</p>
        <ToneBadge tone={tone}>{value}</ToneBadge>
        <p className="text-xs text-muted-foreground">
          {last_at ? `The last good one is from ${formatDate(last_at, true)}${size_bytes ? ` (${formatBytes(size_bytes)})` : ''}. ` : ''}
          {is_on ? 'One is made every day, and read again to check it.' : `No copies of VOCHE are made at the moment. ${why_off}.`}
        </p>
        {is_on && error && <p className="text-xs break-words">Reason: {error}</p>}
      </div>
      {isAdmin && is_on && (
        <Button size="sm" variant="outline" onClick={() => make.mutate()} disabled={make.isPending}>
          {make.isPending ? 'Making a backup...' : 'Make one now'}
        </Button>
      )}
    </Card>
  );
}

function Stat({ icon, label, value, tone, note }: { icon: ReactNode; label: string; value: string; tone?: Tone; note?: string }) {
  return (
    <Card className="p-5 space-y-2">
      <p className="text-sm text-muted-foreground flex items-center gap-2">{icon} {label}</p>
      {tone ? <ToneBadge tone={tone}>{value}</ToneBadge> : <p className="text-2xl font-bold">{value}</p>}
      {note && <p className="text-xs text-muted-foreground">{note}</p>}
    </Card>
  );
}

function capitalize(value: string): string {
  return value ? value[0].toUpperCase() + value.slice(1) : value;
}
