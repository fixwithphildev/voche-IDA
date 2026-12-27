import { Fragment, type ReactNode } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Navigate, useNavigate, useSearchParams } from 'react-router-dom';
import { BookOpen, Building2, CalendarDays, ClipboardCheck, Contact, DoorOpen, FileSignature, FolderKanban, Gavel, GraduationCap, HandCoins, KeyRound, LayoutDashboard, ListChecks, Loader2, Lock, LogOut, Mail, Network, Newspaper, NotebookPen, Vote } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { PageHeader } from '../../components/ui/PageHeader';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../../components/ui/select';
import { useAuthContext } from '../../contexts/AuthContext';
import { staffSession } from '../../lib/staffSession';
import { isAdmin } from '../../utils/userTypes';
import { staffService, type StaffMe } from '../../services/staffService';
import { useDialogClasses } from '../Admin/adminUtils';
import EmailsDialog from './EmailsDialog';
import { drafts } from './meetingText';
import StaffAgreements from './StaffAgreements';
import StaffBoard from './StaffBoard';
import StaffBodies from './StaffBodies';
import StaffCalendar from './StaffCalendar';
import StaffDashboard from './StaffDashboard';
import StaffDepartments from './StaffDepartments';
import StaffDirectory from './StaffDirectory';
import StaffFunding from './StaffFunding';
import StaffLearning from './StaffLearning';
import StaffLeaving from './StaffLeaving';
import StaffLinks from './StaffLinks';
import StaffMeetings from './StaffMeetings';
import StaffNews from './StaffNews';
import StaffOnboarding from './StaffOnboarding';
import StaffPeople from './StaffPeople';
import StaffPolls from './StaffPolls';
import StaffProjects from './StaffProjects';
import StaffTasks from './StaffTasks';
import { myRoleText, STAFF_KEY } from './staffRoles';

type TabId = 'dashboard' | 'news' | 'polls' | 'calendar' | 'meetings' | 'board' | 'links' | 'learning' | 'bodies' | 'directory' | 'departments' | 'agreements' | 'tasks' | 'projects' | 'fundraising' | 'onboarding' | 'leaving' | 'people';

/** Who can get in and with which role: for those who manage people, and the body's admins. */
const seesAccess = (me: StaffMe) => me.sees_all_bodies || me.bodies.some(b => b.my_role === 'admin');

const TABS: { id: TabId; label: string; icon: ReactNode; shown?: (me: StaffMe) => boolean }[] = [
  { id: 'dashboard', label: 'Dashboard', icon: <LayoutDashboard size={16} />, shown: me => me.sees_records },
  { id: 'news', label: 'News', icon: <Newspaper size={16} /> },
  { id: 'polls', label: 'Polls', icon: <Vote size={16} /> },
  { id: 'calendar', label: 'Calendar', icon: <CalendarDays size={16} /> },
  { id: 'meetings', label: 'Meeting notes', icon: <NotebookPen size={16} /> },
  { id: 'board', label: 'Board room', icon: <Gavel size={16} />, shown: me => me.board !== 'no' },
  { id: 'links', label: 'Handbook and links', icon: <BookOpen size={16} /> },
  { id: 'learning', label: 'Learning', icon: <GraduationCap size={16} /> },
  { id: 'bodies', label: 'Bodies', icon: <Building2 size={16} /> },
  { id: 'directory', label: 'Staff directory', icon: <Contact size={16} /> },
  { id: 'departments', label: 'Departments', icon: <Network size={16} /> },
  { id: 'agreements', label: 'Agreements', icon: <FileSignature size={16} /> },
  { id: 'tasks', label: 'Tasks', icon: <ListChecks size={16} /> },
  { id: 'projects', label: 'Projects', icon: <FolderKanban size={16} /> },
  { id: 'fundraising', label: 'Fundraising', icon: <HandCoins size={16} /> },
  { id: 'onboarding', label: 'Onboarding', icon: <ClipboardCheck size={16} />, shown: me => me.sees_onboarding },
  { id: 'leaving', label: 'Leaving', icon: <DoorOpen size={16} />, shown: me => me.sees_leaving },
  { id: 'people', label: 'People and access', icon: <KeyRound size={16} />, shown: seesAccess },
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
    drafts.clear();
  };
}

/** The staff area at /staff. The server decides who gets in: people with a staff login, and VOCHE admins. */
export default function StaffArea() {
  const { user, isLoading } = useAuthContext();
  const [params, setParams] = useSearchParams();
  const signOut = useStaffSignOut();
  const classes = useDialogClasses();
  const emailsOpen = params.get('emails') === '1';  // the link in every email
  const mayAsk = !!staffSession.get() || isAdmin(user);
  const me = useQuery({ queryKey: [...STAFF_KEY, 'me'], queryFn: staffService.me, enabled: mayAsk, retry: false });

  if ((!mayAsk && !isLoading) || (me.error as { status?: number } | null)?.status === 401) return <Navigate to={`/staff/login${emailsOpen ? '?emails=1' : ''}`} replace />;
  if (!mayAsk || me.isLoading) {
    return (
      <div className="min-h-[50vh] flex items-center justify-center" aria-busy="true">
        <Loader2 className="animate-spin text-primary-color" size={32} />
      </div>
    );
  }
  if (!me.data) return <NotAllowed error={me.error} onRetry={() => me.refetch()} />;

  const staff = me.data;
  // Those who are new or leave begin with their checklist
  const isFirst = (id: TabId) => (staff.onboarding_open && id === 'onboarding') || (staff.leaving_myself && id === 'leaving');
  const tabs = TABS.filter(t => !t.shown || t.shown(staff)).sort((a, b) => Number(isFirst(b.id)) - Number(isFirst(a.id)));
  const waiting: Partial<Record<TabId, number>> = {
    news: staff.news_unread, polls: staff.polls_waiting, board: staff.board_new, agreements: staff.agreements_waiting, tasks: staff.tasks_waiting, projects: staff.projects_waiting, fundraising: staff.funding_waiting, onboarding: staff.onboarding_waiting, leaving: staff.leaving_waiting,
  };
  const tab = tabs.find(t => t.id === params.get('tab'))?.id ?? tabs[0].id;
  const show = (id: TabId) => setParams(id === tabs[0].id ? {} : { tab: id }, { replace: true });
  const elsewhere = tabs.filter(t => t.id !== tab && waiting[t.id]);
  const showEmails = (open: boolean) => setParams(now => {
    const next = new URLSearchParams(now);
    if (open) next.set('emails', '1'); else next.delete('emails');
    return next;
  }, { replace: true });
  const onDark = 'bg-transparent text-white border-white/40 hover:bg-white/10 hover:text-white';

  return (
    <div className="container mx-auto p-4 md:p-8 max-w-6xl animate-in fade-in duration-500">
      <PageHeader
        title="Staff area"
        description={staff.sees_all_bodies
          ? 'The bodies that run VOCHE together, and the people who work for them.'
          : 'Your body on VOCHE, and the people you work with.'}
        badgeText={myRoleText(staff)}
        action={(staff.staff_login || staff.superadmin) && (
          <div className="space-y-2 md:text-right">
            {staff.staff_login && <p className="text-sm text-white/90 break-all">{staff.full_name}<br />{staff.email}</p>}
            <div className="flex flex-wrap gap-2 md:justify-end">
              <Button variant="outline" size="sm" onClick={() => showEmails(true)} className={onDark}><Mail /> My emails</Button>
              {staff.staff_login && <Button variant="outline" size="sm" onClick={signOut} className={onDark}><LogOut /> Sign out</Button>}
            </div>
          </div>
        )}
      />

      {/* A phone has no room for this many tabs */}
      <div className="md:hidden">
        <Select value={tab} onValueChange={id => show(id as TabId)}>
          <SelectTrigger className="w-full h-12 text-base font-medium" aria-label="Staff area sections"><SelectValue /></SelectTrigger>
          <SelectContent className={classes.menu}>
            {tabs.map(t => (
              <SelectItem key={t.id} value={t.id} className={`cursor-pointer min-h-11 ${classes.option}`}>
                <span className="flex items-center gap-2.5">{t.icon} {t.label} <Waiting tab={t.id} count={waiting[t.id]} /></span>
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        {elsewhere.length > 0 && (
          <p className="mt-2 text-sm text-muted-foreground">
            Something for you in {elsewhere.map((t, i) => (
              <Fragment key={t.id}>{i > 0 && ', '}<button type="button" onClick={() => show(t.id)} className="font-medium text-primary hover:underline cursor-pointer py-1.5">{t.label}</button></Fragment>
            ))}
          </p>
        )}
      </div>
      <div className="hidden md:flex flex-wrap gap-2" role="tablist" aria-label="Staff area sections">
        {tabs.map(t => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            onClick={() => show(t.id)}
            className={`flex items-center gap-2 whitespace-nowrap rounded-full px-4 py-2 text-sm font-medium border transition-colors cursor-pointer ${
              tab === t.id
                ? 'bg-primary-color text-primary-foreground border-primary-color shadow-sm'
                : 'border-[hsl(var(--border))] text-muted-foreground hover:text-foreground hover:bg-muted/40'
            }`}
          >
            {t.icon}
            {t.label}
            <Waiting tab={t.id} count={waiting[t.id]} onColour={tab === t.id} />
          </button>
        ))}
      </div>

      <div className="mt-6" role="tabpanel">
        {tab === 'dashboard' && <StaffDashboard me={staff} />}
        {tab === 'news' && <StaffNews me={staff} />}
        {tab === 'calendar' && (
          <StaffCalendar
            me={staff} onOpenTask={task => setParams({ tab: 'tasks', task })} onOpenCall={call => setParams({ tab: 'fundraising', call })}
            onOpenProject={project => setParams({ tab: 'projects', project })}
            onOpenNotes={e => setParams({ tab: 'meetings', ...(e.notes_id ? { meeting: e.notes_id } : { write: 'new', entry: e.id, day: e.day }) })}
          />
        )}
        {tab === 'meetings' && <StaffMeetings me={staff} />}
        {tab === 'polls' && <StaffPolls me={staff} />}
        {tab === 'board' && staff.board !== 'no' && <StaffBoard />}
        {tab === 'links' && <StaffLinks me={staff} />}
        {tab === 'learning' && <StaffLearning me={staff} />}
        {tab === 'bodies' && <StaffBodies bodies={staff.bodies} onShowPeople={body => setParams({ tab: 'directory', body })} />}
        {tab === 'directory' && <StaffDirectory me={staff} />}
        {tab === 'departments' && (
          <StaffDepartments me={staff} onShowPeople={d => setParams({ tab: 'directory', body: d.org_id, department: d.id })} />
        )}
        {tab === 'agreements' && <StaffAgreements me={staff} />}
        {tab === 'tasks' && <StaffTasks me={staff} />}
        {tab === 'projects' && <StaffProjects me={staff} />}
        {tab === 'fundraising' && <StaffFunding me={staff} />}
        {tab === 'onboarding' && <StaffOnboarding me={staff} />}
        {tab === 'leaving' && <StaffLeaving me={staff} />}
        {tab === 'people' && <StaffPeople me={staff} />}
      </div>
      {emailsOpen && <EmailsDialog me={staff} onClose={() => showEmails(false)} />}
    </div>
  );
}

function Waiting({ tab, count, onColour = false }: { tab: TabId; count?: number; onColour?: boolean }) {
  if (!count) return null;
  return (
    <span
      className={`min-w-5 h-5 px-1.5 rounded-full text-xs font-semibold inline-flex items-center justify-center ${onColour ? 'bg-white text-zinc-900' : 'bg-primary-color text-primary-foreground'}`}
      aria-label={`, ${count} ${tab === 'news' || tab === 'board' ? 'new' : 'waiting for you'}`}
    >
      {count}
    </span>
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
