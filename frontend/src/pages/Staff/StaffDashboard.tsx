import { useRef, useState, type ReactNode } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { toast } from 'sonner';
import { AlertTriangle, CalendarCheck, CalendarX, Check, ClipboardCheck, DoorOpen, Download, FileSignature, FolderKanban, LifeBuoy, Mail } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../../components/ui/select';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type DashboardPerson, type StaffMe } from '../../services/staffService';
import { EmptyState, LoadingCards, ToneBadge } from '../Admin/AdminParts';
import { formatDate, useDialogClasses, type Tone } from '../Admin/adminUtils';
import ProjectRows from './ProjectRows';
import { isOver, leadsOf } from './projectStates';
import { AGREEMENT_STATES, agreementNews, dayText, ONBOARDING_STATES, STAFF_KEY } from './staffRoles';
import TaskHealth, { addUp } from './TaskHealth';

type Section = 'projects' | 'tasks' | 'onboarding' | 'agreements' | 'dates' | 'checkins';

const people_ = (n: number) => `${n} ${n === 1 ? 'person' : 'people'}`;
const byDay = (day: 'start_date' | 'end_date' | 'next_checkin_on' | 'agreement_since') =>
  (a: DashboardPerson, b: DashboardPerson) => (a[day] ?? '').localeCompare(b[day] ?? '');

const leavingSteps = (p: Pick<DashboardPerson, 'leaving_done' | 'leaving_steps' | 'leaving_next'>) =>
  p.leaving_next ? `${p.leaving_done} of ${p.leaving_steps} steps done · next: ${p.leaving_next}` : 'everything is done';

/** How everyone is doing, for HR and management. The server counts, this page filters by body and groups. */
export default function StaffDashboard({ me }: { me: StaffMe }) {
  const [params, setParams] = useSearchParams();
  const classes = useDialogClasses();
  const { handleError } = useErrorHandler();
  const sections = useRef<Partial<Record<Section, HTMLElement | null>>>({});
  const board = useQuery({ queryKey: [...STAFF_KEY, 'dashboard'], queryFn: staffService.dashboard, staleTime: 0 });
  const projects = useQuery({ queryKey: [...STAFF_KEY, 'projects'], queryFn: staffService.projects, staleTime: 0 });
  const bodyId = me.bodies.find(b => b.org_id === params.get('body'))?.org_id;
  const download = useMutation({
    mutationFn: (what: 'people' | 'tasks' | 'projects') => staffService.saveDashboard(what, bodyId),
    onSuccess: () => toast.success('The file is in your downloads. Keep it private: it has personal details'),
    onError: (err) => handleError(err, 'The file could not be made.'),
  });

  if (board.isLoading || projects.isLoading) return <LoadingCards />;
  if (!board.data || !projects.data) {
    return <EmptyState icon={<AlertTriangle size={22} />} title="Could not load the dashboard" text="Check your connection and try again." />;
  }
  const inBody = <T extends { org_id?: string | null }>(list: T[]) => list.filter(p => !bodyId || p.org_id === bodyId);
  const people = inBody(board.data.people);
  const left = inBody(board.data.left);
  const severalBodies = me.bodies.length > 1 && !bodyId;
  const where = (p: Pick<DashboardPerson, 'job_title' | 'department_name' | 'body_name'>) =>
    [p.job_title, p.department_name ?? 'No department', severalBodies && (p.body_name ?? 'All bodies')].filter(Boolean).join(' · ');

  const now = inBody(projects.data.projects).filter(p => !isOver(p.stage));
  const [red, amber] = [now.filter(p => p.health === 'red'), now.filter(p => p.health === 'amber')];
  // On track, but someone should still look at them
  const unclear = now.filter(p => p.health === 'green' && (p.passed || p.quiet || leadsOf(p).length === 0));
  const lookAt = [...red, ...amber, ...unclear];
  const tasks = addUp(people);
  const open = tasks.on_track + tasks.blocked + tasks.late;
  const withChecklist = people.filter(p => p.onboarding_status);
  const behind = withChecklist.filter(p => p.onboarding_status === 'late').sort(byDay('start_date'));
  const busy = withChecklist.filter(p => p.onboarding_status === 'in_progress').sort(byDay('start_date'));
  const finished = withChecklist.length - behind.length - busy.length;
  const withAgreement = people.filter(p => p.agreement_status);
  const approved = withAgreement.filter(p => p.agreement_status === 'approved').length;
  const stuck = withAgreement.filter(p => p.agreement_stuck).sort(byDay('agreement_since'));
  const underway = withAgreement.filter(p => p.agreement_status !== 'approved' && !p.agreement_stuck).sort(byDay('agreement_since'));
  const joining = people.filter(p => p.joining).sort(byDay('start_date'));
  const leaving = people.filter(p => p.leaving_status).sort(byDay('end_date'));
  const leavingLate = [...leaving, ...left].filter(p => p.leaving_status === 'late').length;
  const noStart = people.filter(p => !p.start_date).length;
  const checkedIn = people.filter(p => p.next_checkin_on);
  const late = checkedIn.filter(p => p.checkin_due).sort(byDay('next_checkin_on'));

  const tiles: { id: Section; label: string; value: number; text: string; icon: ReactNode }[] = [
    { id: 'projects', label: 'Projects in need of help', value: red.length, icon: <LifeBuoy size={18} />,
      text: `of ${now.length}${amber.length ? `, and ${amber.length} ${amber.length === 1 ? 'needs' : 'need'} attention` : ''}` },
    { id: 'tasks', label: 'Late tasks', value: tasks.late, icon: <AlertTriangle size={18} />,
      text: `of ${open} open${tasks.blocked ? `, and ${tasks.blocked} blocked` : ''}` },
    { id: 'onboarding', label: 'Onboarding late', value: behind.length, icon: <ClipboardCheck size={18} />,
      text: `${finished} of ${withChecklist.length} finished` },
    { id: 'agreements', label: 'Agreements stuck', value: stuck.length, icon: <FileSignature size={18} />,
      text: `${approved} of ${withAgreement.length} approved` },
    { id: 'dates', label: 'Leaving soon', value: leaving.length, icon: <CalendarX size={18} />,
      text: leavingLate ? `${leavingLate} with a late step` : 'in the next 30 days' },
    { id: 'checkins', label: 'Check-ins late', value: late.length, icon: <CalendarCheck size={18} />,
      text: `of ${people_(checkedIn.length)} with open tasks` },
  ];
  const section = (id: Section, title: string, text: string, children: ReactNode) => (
    <section ref={element => { sections.current[id] = element; }} aria-labelledby={`dashboard-${id}`} className="space-y-4 scroll-mt-24">
      <div>
        <h2 id={`dashboard-${id}`} className="text-lg font-semibold">{title}</h2>
        <p className="text-sm text-muted-foreground max-w-3xl">{text}</p>
      </div>
      {children}
    </section>
  );
  const agreementRow = (p: DashboardPerson) => (
    <PersonRow key={p.staff_id} name={p.full_name} about={where(p)} email={p.email}
      tone={p.agreement_stuck ? 'red' : AGREEMENT_STATES[p.agreement_status!].tone} badge={AGREEMENT_STATES[p.agreement_status!].label}
      text={`${agreementNews({ ...p, status: p.agreement_status! })}${p.agreement_stuck ? ` · nothing since ${dayText(p.agreement_since)}` : ''}`} />
  );

  return (
    <div className="space-y-10">
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-3">
          {me.bodies.length > 1 && (
            <Select value={bodyId ?? 'all'} onValueChange={v => setParams({ tab: 'dashboard', ...(v !== 'all' && { body: v }) }, { replace: true })}>
              <SelectTrigger className="w-full sm:w-72" aria-label="Body"><SelectValue /></SelectTrigger>
              <SelectContent className={classes.menu}>
                <SelectItem value="all" className={`cursor-pointer ${classes.option}`}>All bodies</SelectItem>
                {me.bodies.map(b => <SelectItem key={b.org_id} value={b.org_id} className={`cursor-pointer ${classes.option}`}>{b.name}</SelectItem>)}
              </SelectContent>
            </Select>
          )}
          <div className="grid grid-cols-2 sm:flex gap-2 w-full sm:w-auto sm:ml-auto">
            {(['people', 'tasks', 'projects'] as const).map(what => (
              <Button key={what} variant="outline" className="last:col-span-2" onClick={() => download.mutate(what)} disabled={download.isPending}
                aria-label={`Download the ${what} as a spreadsheet file`}>
                <Download /> {what[0].toUpperCase() + what.slice(1)} (CSV)
              </Button>
            ))}
          </div>
        </div>
        <ul className="grid grid-cols-2 md:grid-cols-3 gap-3 sm:gap-4">
          {tiles.map(t => (
            <li key={t.id}>
              <button
                type="button" onClick={() => sections.current[t.id]?.scrollIntoView({ behavior: 'smooth' })}
                className="h-full w-full flex flex-col items-start text-left rounded-xl border border-[hsl(var(--border))] bg-card p-4 sm:p-5 cursor-pointer transition-colors hover:border-primary-color/50"
              >
                <span className="flex items-center gap-2 text-sm text-muted-foreground">
                  <span className={t.value ? 'text-primary-color' : ''} aria-hidden>{t.value ? t.icon : <Check size={18} />}</span> {t.label}
                </span>
                <span className="block text-3xl font-semibold mt-2">{t.value}</span>
                <span className="block text-sm text-muted-foreground mt-1">{t.text}</span>
              </button>
            </li>
          ))}
        </ul>
      </div>

      {section('projects', 'Projects',
        'Those that need help or attention, and those with a deadline that has passed, no news for a month, or nobody who leads them.',
        <>
          {lookAt.length > 0
            ? <ProjectRows projects={lookAt.slice(0, FIRST)} severalBodies={severalBodies} onOpen={project => { setParams({ tab: 'projects', project }); window.scrollTo({ top: 0 }); }} />
            : <Card className="p-5"><p className="text-sm text-muted-foreground">{now.length ? 'All projects are on track.' : 'No project is planned or running now.'}</p></Card>}
          <Button variant="outline" onClick={() => { setParams({ tab: 'projects' }); window.scrollTo({ top: 0 }); }}><FolderKanban /> All projects</Button>
          {lookAt.length > FIRST && <span className="ml-3 text-sm text-muted-foreground">{lookAt.length - FIRST} more like these are in the list.</span>}
        </>)}

      {section('tasks', 'Deliverables and tasks',
        "Deliverables, tasks given by a lead or HR, and those from projects and meetings. What people add for themselves doesn't count. A blocked task that is late counts as late.",
        <TaskHealth
          key={bodyId} people={people} severalBodies={severalBodies}
          onOpenPerson={id => { setParams({ tab: 'tasks', show: 'led', person: id }); window.scrollTo({ top: 0 }); }}
        />)}

      {section('onboarding', 'Onboarding',
        `${finished} finished, ${busy.length} in progress and ${behind.length} late. Late means that a step is past its date.`,
        <>
          <Rows empty={withChecklist.length ? 'Everyone has finished.' : 'Nobody has a checklist now. It starts by itself for those with a start date in the last 30 days or later.'}>
            {[...behind, ...busy].map(p => (
              <PersonRow key={p.staff_id} name={p.full_name} about={where(p)} email={p.email}
                tone={ONBOARDING_STATES[p.onboarding_status!].tone} badge={ONBOARDING_STATES[p.onboarding_status!].label}
                text={`${p.onboarding_done} of ${p.onboarding_steps} steps done · next: ${p.onboarding_next}`} />
            ))}
          </Rows>
          <Button variant="outline" onClick={() => { setParams({ tab: 'onboarding', show: 'people' }); window.scrollTo({ top: 0 }); }}>
            <ClipboardCheck /> Everyone's checklists
          </Button>
        </>)}

      {section('agreements', 'Goals and learning agreements',
        `${approved} approved, ${underway.length} in progress and ${stuck.length} stuck. Stuck means that nothing has happened for two weeks.`,
        <Rows empty="Everyone's agreement is approved.">{[...stuck, ...underway].map(agreementRow)}</Rows>)}

      {section('dates', 'Joining and leaving',
        `From 30 days ago to 30 days from now.${noStart ? ` ${people_(noStart)} ${noStart === 1 ? 'has' : 'have'} no start date yet, so they may be missing here. HR can add it in the staff directory.` : ''}`,
        <div className="grid gap-6 xl:grid-cols-2 items-start">
          <div className="space-y-2">
            <h3 className="text-sm font-semibold">Joining ({joining.length})</h3>
            <Rows empty="Nobody joins around now.">
              {joining.map(p => (
                <PersonRow key={p.staff_id} name={p.full_name} about={where(p)} email={p.email} narrow
                  tone={p.joining === 'new' ? 'green' : 'blue'} badge={p.joining === 'new' ? 'New' : 'Starts soon'}
                  text={`${p.joining === 'new' ? 'Started on' : 'Starts on'} ${dayText(p.start_date)}`} />
              ))}
            </Rows>
          </div>
          <div className="space-y-2">
            <h3 className="text-sm font-semibold">Leaving ({leaving.length + left.length})</h3>
            <Rows empty="Nobody leaves around now.">
              {[
                ...leaving.map(p => (
                  <PersonRow key={p.staff_id} name={p.full_name} about={where(p)} email={p.email} narrow
                    tone={p.leaving_status === 'late' ? 'red' : 'amber'} badge={p.leaving_status === 'late' ? 'Leaves soon, late' : 'Leaves soon'}
                    text={`Last day ${dayText(p.end_date)} · ${leavingSteps(p)}`} />
                )),
                ...left.map(p => (
                  <PersonRow key={p.staff_id} name={p.full_name} about={where(p)} narrow
                    tone={p.leaving_status === 'late' ? 'red' : 'gray'} badge={p.leaving_status === 'late' ? 'Left, late' : 'Left'}
                    text={[`Left on ${dayText(p.left_on)}`, p.leaving_status && leavingSteps(p)].filter(Boolean).join(' · ')} />
                )),
              ]}
            </Rows>
            <Button variant="outline" onClick={() => { setParams({ tab: 'leaving', show: 'people' }); window.scrollTo({ top: 0 }); }}>
              <DoorOpen /> Everyone who leaves
            </Button>
          </div>
        </div>)}

      {section('checkins', 'Who has not checked in',
        "VOCHE doesn't send emails yet. The Email button opens a message in your own mail program.",
        <>
          <Rows empty="Everyone with open tasks is up to date.">
            {late.map(p => (
              <PersonRow key={p.staff_id} name={p.full_name} about={where(p)} email={p.email} tone="amber" badge="Not checked in yet"
                text={`Was due ${dayText(p.next_checkin_on)} · ${p.last_checkin_at ? `last check-in ${formatDate(p.last_checkin_at, false)}` : 'no check-in so far'}`} />
            ))}
          </Rows>
          <Button variant="outline" onClick={() => { setParams({ tab: 'tasks', show: 'checkins' }); window.scrollTo({ top: 0 }); }}>
            <CalendarCheck /> Everyone's check-ins
          </Button>
        </>)}
    </div>
  );
}

const FIRST = 6;

/** The first few, and the others on request. */
function Rows({ children, empty }: { children: ReactNode[]; empty: string }) {
  const [all, setAll] = useState(false);
  if (children.length === 0) return <Card className="p-5"><p className="text-sm text-muted-foreground">{empty}</p></Card>;
  return (
    <div className="space-y-3">
      <Card className="divide-y divide-[hsl(var(--border))]">{all ? children : children.slice(0, FIRST)}</Card>
      {children.length > FIRST && (
        <Button variant="ghost" size="sm" onClick={() => setAll(!all)}>{all ? 'Show fewer' : `Show all ${children.length}`}</Button>
      )}
    </div>
  );
}

function PersonRow({ name, about, email, tone, badge, text, narrow }: {
  name: string; about: string; email?: string | null; tone: Tone; badge: string; text: string; narrow?: boolean;
}) {
  return (
    <div className="p-4 flex flex-wrap items-center gap-x-4 gap-y-2">
      <div className="flex-1 min-w-[180px]">
        <p className="font-medium break-words">{name}</p>
        <p className="text-sm text-muted-foreground break-words">{about}</p>
      </div>
      <div className={`order-last sm:order-none w-full space-y-1 ${narrow ? 'sm:w-52' : 'sm:w-80'}`}>
        <ToneBadge tone={tone}>{badge}</ToneBadge>
        <p className="text-sm text-muted-foreground break-words">{text}</p>
      </div>
      {email && (
        <Button variant="outline" size="sm" asChild>
          <a href={`mailto:${email}`} aria-label={`Email ${name}`} title={`Email ${name}`}><Mail /> {!narrow && 'Email'}</a>
        </Button>
      )}
    </div>
  );
}
