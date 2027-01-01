import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Navigate, useNavigate, useSearchParams } from 'react-router-dom';
import { BookOpen, Building2, CalendarDays, ClipboardCheck, Contact, DoorOpen, FileSignature, FolderKanban, Gavel, GraduationCap, HandCoins, KeyRound, LayoutDashboard, ListChecks, Loader2, Lock, LogOut, Mail, Network, Newspaper, NotebookPen, Vote } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import WorkArea, { type WorkGroup, type WorkSection } from '../../components/WorkArea';
import { useAuthContext } from '../../contexts/AuthContext';
import { staffSession } from '../../lib/staffSession';
import { isAdmin } from '../../utils/userTypes';
import { staffService, type StaffMe } from '../../services/staffService';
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

type Section = WorkSection<TabId> & { shown?: (me: StaffMe) => boolean };

/** The side menu. Everyone sees a group as soon as they may open one thing in it. */
const GROUPS: { label?: string; sections: Section[] }[] = [
  {
    sections: [
      { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard, text: 'How it goes in every body, and where someone needs help.', shown: me => me.sees_records },
    ],
  },
  {
    label: 'News and meetings',
    sections: [
      { id: 'news', label: 'News', icon: Newspaper, text: 'What you should know, from your body and from all bodies together.' },
      { id: 'polls', label: 'Polls', icon: Vote, text: 'Short questions to colleagues. Answer them here, and see what the others think.' },
      { id: 'calendar', label: 'Calendar', icon: CalendarDays, text: 'Meetings, deadlines, events and days off of the people you work with.' },
      { id: 'meetings', label: 'Meeting notes', icon: NotebookPen, text: 'What was said and decided, and who does what until when.' },
      { id: 'board', label: 'Board room', icon: Gavel, text: 'Papers, minutes and resolutions of the board.', shown: me => me.board !== 'no' },
    ],
  },
  {
    label: 'Work',
    sections: [
      { id: 'tasks', label: 'Tasks', icon: ListChecks, text: 'What you have to do, until when, and how it is going.' },
      { id: 'projects', label: 'Projects', icon: FolderKanban, text: 'Who leads each project, until when, and whether it goes well. What needs help comes first.' },
      { id: 'fundraising', label: 'Fundraising', icon: HandCoins, text: 'Calls for funding, their deadlines and what came of them.' },
    ],
  },
  {
    label: 'People',
    sections: [
      { id: 'directory', label: 'Staff directory', icon: Contact, text: 'Who works for which body, what they do and how to reach them.' },
      { id: 'bodies', label: 'Bodies', icon: Building2, text: 'The bodies that run VOCHE together.' },
      { id: 'departments', label: 'Departments', icon: Network, text: 'The teams of each body, and who leads them.' },
    ],
  },
  {
    label: 'HR',
    sections: [
      { id: 'agreements', label: 'Agreements', icon: FileSignature, text: 'Goals and learning agreements, from the first draft to the last signature.' },
      { id: 'learning', label: 'Learning', icon: GraduationCap, text: 'Your learning goals, courses for you, and what you have finished.' },
      { id: 'links', label: 'Handbook and links', icon: BookOpen, text: 'Policies, templates, folders and channels, all in one place.' },
      { id: 'onboarding', label: 'Onboarding', icon: ClipboardCheck, text: 'The first steps for people who are new.', shown: me => me.sees_onboarding },
      { id: 'leaving', label: 'Leaving', icon: DoorOpen, text: 'The last steps for people who leave, and those who have left.', shown: me => me.sees_leaving },
      { id: 'people', label: 'People and access', icon: KeyRound, text: 'Who can open the staff area, and what they can do in it.', shown: seesAccess },
    ],
  },
];

/** The groups this person may see, with what waits for them. Those who are new or leave begin with their checklist. */
function menuFor(me: StaffMe): WorkGroup<TabId>[] {
  const waiting: Partial<Record<TabId, number>> = {
    news: me.news_unread, polls: me.polls_waiting, board: me.board_new, agreements: me.agreements_waiting, tasks: me.tasks_waiting,
    projects: me.projects_waiting, fundraising: me.funding_waiting, onboarding: me.onboarding_waiting, leaving: me.leaving_waiting,
  };
  const isFirst = (id: TabId) => (me.onboarding_open && id === 'onboarding') || (me.leaving_myself && id === 'leaving');
  const groups = GROUPS.map(group => ({
    label: group.label,
    sections: group.sections.filter(s => !s.shown || s.shown(me)).map(({ shown: _, ...s }) => ({
      ...s, count: waiting[s.id], countText: s.id === 'news' || s.id === 'board' ? 'new' : 'waiting for you',
    })),
  }));
  const first = groups.flatMap(g => g.sections).filter(s => isFirst(s.id));
  return [{ sections: first }, ...groups.map(g => ({ ...g, sections: g.sections.filter(s => !isFirst(s.id)) }))].filter(g => g.sections.length > 0);
}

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
  const groups = menuFor(staff);
  const tabs = groups.flatMap(g => g.sections);
  const tab = tabs.find(t => t.id === params.get('tab'))?.id ?? tabs[0].id;
  const showEmails = (open: boolean) => setParams(now => {
    const next = new URLSearchParams(now);
    if (open) next.set('emails', '1'); else next.delete('emails');
    return next;
  }, { replace: true });

  return (
    <>
      <WorkArea
        name="Staff area" address="/staff" groups={groups} current={tab}
        person={(
          <div className="space-y-1 text-sm">
            {staff.staff_login && <p className="break-words font-semibold" title={staff.email}>{staff.full_name || staff.email}</p>}
            <p className="text-muted-foreground">{myRoleText(staff)}</p>
            {(staff.staff_login || staff.superadmin) && (
              <div className="-ml-2 flex flex-wrap">
                <Button variant="ghost" size="sm" className="px-2" onClick={() => showEmails(true)}><Mail /> My emails</Button>
                {staff.staff_login && <Button variant="ghost" size="sm" className="px-2" onClick={signOut}><LogOut /> Sign out</Button>}
              </div>
            )}
          </div>
        )}
      >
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
      </WorkArea>
      {emailsOpen && <EmailsDialog me={staff} onClose={() => showEmails(false)} />}
    </>
  );
}

function NotAllowed({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const signOut = useStaffSignOut();
  const { status, message } = (error ?? {}) as { status?: number; message?: string };
  const refused = status === 403;

  return (
    <div className="mx-auto max-w-xl min-h-[50vh] flex items-center">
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
