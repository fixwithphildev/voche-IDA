import { useState, type ReactNode } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { toast } from 'sonner';
import { AlertTriangle, Award, ChevronDown, ChevronRight, CircleCheck, ExternalLink, GraduationCap, Pencil, Plus, Trash2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type Learner, type Learning, type LearningGoal, type LearningRecord, type StaffLink, type StaffMe } from '../../services/staffService';
import { DecisionDialog, EmptyState, LoadingCards, ToneBadge } from '../Admin/AdminParts';
import LearningDialog, { type Finished } from './LearningDialog';
import { OutsideLink } from './LongText';
import PickOne from './PickOne';
import { dayText, LEARNING_TYPES, newsFor, STAFF_KEY } from './staffRoles';
import ViewSwitch from './ViewSwitch';

const kindOf = (r: LearningRecord) => typeof r.goal === 'number' ? 'Learning goal' : r.course_id ? 'Course' : 'Training';

/** What people learn: the goals of their agreement, the courses, and what they have finished. */
export default function StaffLearning({ me }: { me: StaffMe }) {
  const [params, setParams] = useSearchParams();
  const learning = useQuery({ queryKey: [...STAFF_KEY, 'learning'], queryFn: staffService.learning });
  if (learning.isLoading) return <LoadingCards />;
  if (!learning.data) return <EmptyState icon={<AlertTriangle size={22} />} title="Could not load this" text="Check your connection and try again." />;

  const others = learning.data.people.filter(p => !p.is_mine);
  const view = params.get('show') === 'others' && others.length > 0 ? 'others' : 'mine';
  return (
    <div className="space-y-6">
      {others.length > 0 && (
        <div className="flex">
          <ViewSwitch
            label="Whose learning" view={view} onChange={show => setParams({ tab: 'learning', ...(show === 'others' && { show }) }, { replace: true })}
            views={[{ id: 'mine' as const, label: 'My learning' }, { id: 'others' as const, label: me.sees_records ? 'Everyone' : 'My team' }]}
          />
        </div>
      )}
      {view === 'mine' ? <Mine learning={learning.data} severalBodies={me.bodies.length > 1} /> : <Others people={others} courses={learning.data.courses} />}
    </div>
  );
}

function Part({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3"><h2 className="text-lg font-semibold">{title}</h2>{action}</div>
      {children}
    </section>
  );
}

function Mine({ learning: { people, courses, can_record }, severalBodies }: { learning: Learning; severalBodies: boolean }) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [finished, setFinished] = useState<Finished | null>(null);
  const [removing, setRemoving] = useState<LearningRecord | null>(null);
  const remove = useMutation({
    mutationFn: (r: LearningRecord) => staffService.removeLearning(r.id),
    onSuccess: async () => { await queryClient.invalidateQueries({ queryKey: [...STAFF_KEY, 'learning'] }); toast.success('It is off your list'); },
    onError: (err) => handleError(err, 'This could not be removed.'),
    onSettled: () => setRemoving(null),
  });
  // Someone who works for two bodies has an agreement in each
  const mine = people.filter(p => p.is_mine);
  const goals = mine.flatMap(p => p.goals);
  const records = mine.flatMap(p => p.records).sort((a, b) => b.finished_on.localeCompare(a.finished_on));
  const lastTime = (c: StaffLink) => records.find(r => r.course_id === c.id)?.finished_on;

  return (
    <div className="space-y-8 max-w-3xl">
      {can_record && (
        <Part title="My learning goals">
          {goals.length === 0 ? (
            <p className="text-sm text-muted-foreground">They come from your agreement, once HR has approved it.</p>
          ) : (
            <Card className="divide-y divide-[hsl(var(--border))]">
              {goals.map(g => (
                <div key={`${g.agreement_id}${g.number}`} className="p-4 flex flex-wrap items-center justify-between gap-3">
                  <GoalText goal={g} />
                  {!g.finished_on && (
                    <Button variant="outline" size="sm" onClick={() => setFinished({ name: g.goal, about: { agreement_id: g.agreement_id, goal: g.number } })} aria-label={`I reached this goal: ${g.goal}`}>I reached it</Button>
                  )}
                </div>
              ))}
            </Card>
          )}
        </Part>
      )}

      <Part title="Courses">
        {courses.length === 0 ? (
          <p className="text-sm text-muted-foreground">No courses yet. HR, management and leads add them under “Handbook and links”.</p>
        ) : (
          <ul className="grid gap-4 sm:grid-cols-2">
            {courses.map(c => (
              <li key={c.id}>
                <Card className="p-5 h-full flex flex-col gap-2">
                  <h3 className="font-semibold leading-snug break-words">
                    <a href={c.link} target="_blank" rel="noopener noreferrer" className="hover:text-primary-color hover:underline">
                      {c.title} <ExternalLink size={14} className="inline align-baseline text-muted-foreground" aria-label="(opens in a new tab)" />
                    </a>
                  </h3>
                  {c.text && <p className="text-sm break-words whitespace-pre-line">{c.text}</p>}
                  <p className="text-sm text-muted-foreground">For {newsFor(c, severalBodies)}</p>
                  {can_record && (
                    <div className="flex flex-wrap items-center gap-2 mt-auto pt-1">
                      {lastTime(c) && <ToneBadge tone="green"><CircleCheck size={12} aria-hidden /> Finished on {dayText(lastTime(c))}</ToneBadge>}
                      <Button variant="outline" size="sm" onClick={() => setFinished({ name: c.title, about: { course_id: c.id } })} aria-label={`I finished ${c.title}${lastTime(c) ? ' again' : ''}`}>
                        {lastTime(c) ? 'Finished it again' : 'I finished it'}
                      </Button>
                    </div>
                  )}
                </Card>
              </li>
            ))}
          </ul>
        )}
      </Part>

      {can_record && (
        <Part title="What I have finished" action={<Button size="sm" onClick={() => setFinished({ name: null, about: {} })}><Plus /> Add a training</Button>}>
          {records.length === 0 ? (
            <p className="text-sm text-muted-foreground">Nothing yet. Goals and courses come here once you mark them. You can also add a training from somewhere else.</p>
          ) : (
            <Card className="divide-y divide-[hsl(var(--border))]">
              {records.map(r => (
                <div key={r.id} className="p-4 flex flex-wrap items-start justify-between gap-3">
                  <RecordText record={r} />
                  <div className="flex gap-2">
                    <Button variant="outline" size="sm" onClick={() => setFinished({ name: kindOf(r) === 'Training' ? null : r.title, about: {}, record: r })} aria-label={`Change ${r.title}`}><Pencil /> Change</Button>
                    <Button variant="outline" size="sm" onClick={() => setRemoving(r)} aria-label={`Remove ${r.title}`} title="Remove"><Trash2 /></Button>
                  </div>
                </div>
              ))}
            </Card>
          )}
        </Part>
      )}

      {finished && <LearningDialog finished={finished} onClose={() => setFinished(null)} />}
      <DecisionDialog
        config={removing && {
          title: 'Remove this from your list?', description: `“${removing.title}” no longer counts as finished.`, confirmLabel: 'Remove', destructive: true, reason: 'none',
        }}
        pending={remove.isPending} onCancel={() => setRemoving(null)} onConfirm={() => { if (removing) remove.mutate(removing); }}
      />
    </div>
  );
}

function GoalText({ goal: g }: { goal: LearningGoal }) {
  return (
    <div className="min-w-0 space-y-1">
      <p className="break-words">{g.goal}</p>
      <p className="text-sm text-muted-foreground flex flex-wrap items-center gap-2">
        {g.type && LEARNING_TYPES[g.type]}
        {g.finished_on && <ToneBadge tone="green"><CircleCheck size={12} aria-hidden /> Reached on {dayText(g.finished_on)}</ToneBadge>}
      </p>
    </div>
  );
}

function RecordText({ record: r }: { record: LearningRecord }) {
  return (
    <div className="min-w-0 flex-1 basis-60 space-y-1">
      <p className="font-medium break-words">{r.title}</p>
      <p className="text-sm text-muted-foreground">{kindOf(r)} · {dayText(r.finished_on)}</p>
      {r.text && <p className="text-sm break-words whitespace-pre-line">{r.text}</p>}
      {r.link && <OutsideLink link={r.link} />}
    </div>
  );
}

/** My people, or everyone: how far they are, or who has finished one course. */
function Others({ people, courses }: { people: Learner[]; courses: StaffLink[] }) {
  const [courseId, setCourseId] = useState('');
  const course = courses.find(c => c.id === courseId);
  const isFor = (p: Learner) => !course || ((!course.org_id || p.body_name === course.body_name) && (!course.department_id || p.department_name === course.department_name));
  const lastTime = (p: Learner) => p.records.find(r => r.course_id === courseId)?.finished_on;
  const shown = people.filter(isFor);
  return (
    <section className="space-y-4">
      {courses.length > 0 && (
        <div className="w-full sm:w-80">
          <PickOne id="learning-course" label="Who has finished" none="Show everything" value={courseId} onChange={setCourseId} options={courses.map(c => ({ id: c.id, name: c.title }))} />
        </div>
      )}
      {course && <p className="text-sm" aria-live="polite">{shown.filter(lastTime).length} of {shown.length} have finished {course.title}</p>}
      {shown.length === 0 ? <EmptyState icon={<GraduationCap size={22} />} title="Nobody here" text="This course is for others." /> : (
        <Card className="divide-y divide-[hsl(var(--border))]">
          {shown.map(p => <Person key={p.staff_id} person={p} finishedOn={course && (lastTime(p) ?? null)} />)}
        </Card>
      )}
    </section>
  );
}

/** finishedOn: of the chosen course. undefined: none is chosen */
function Person({ person: p, finishedOn }: { person: Learner; finishedOn?: string | null }) {
  const [open, setOpen] = useState(false);
  const reached = p.goals.filter(g => g.finished_on).length;
  const hasMore = p.goals.length > 0 || p.records.length > 0;
  return (
    <div className="p-4">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <div className="flex-1 min-w-[180px]">
          <p className="font-medium break-words">{p.full_name}</p>
          <p className="text-sm text-muted-foreground break-words">{[p.department_name, p.body_name ?? 'All bodies'].filter(Boolean).join(' · ')}</p>
        </div>
        {finishedOn !== undefined ? (
          finishedOn ? <ToneBadge tone="green"><CircleCheck size={12} aria-hidden /> {dayText(finishedOn)}</ToneBadge> : <ToneBadge tone="gray">Not yet</ToneBadge>
        ) : (
          <p className="text-sm text-muted-foreground">
            {p.goals.length ? `${reached} of ${p.goals.length} ${p.goals.length === 1 ? 'goal' : 'goals'} reached` : 'No goals yet'} · {p.records.length} finished
          </p>
        )}
        {hasMore && (
          <Button variant="outline" size="sm" onClick={() => setOpen(!open)} aria-expanded={open} aria-label={`What ${p.full_name} learns`}>
            {open ? <ChevronDown /> : <ChevronRight />} Details
          </Button>
        )}
      </div>
      {open && (
        <div className="mt-4 space-y-4 border-t border-[hsl(var(--border))] pt-4">
          {p.goals.length > 0 && (
            <div className="space-y-2"><h3 className="text-sm font-semibold">Learning goals</h3>{p.goals.map(g => <GoalText key={g.number} goal={g} />)}</div>
          )}
          {p.records.length > 0 && (
            <div className="space-y-3"><h3 className="text-sm font-semibold flex items-center gap-2"><Award size={14} aria-hidden /> Finished</h3>{p.records.map(r => <RecordText key={r.id} record={r} />)}</div>
          )}
        </div>
      )}
    </div>
  );
}
