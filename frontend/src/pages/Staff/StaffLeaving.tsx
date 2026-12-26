import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { AlertTriangle, ArrowLeft, DoorOpen, Plus } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { staffService, type LeavingPerson, type StaffMe } from '../../services/staffService';
import { EmptyState, LoadingCards } from '../Admin/AdminParts';
import ChecklistPeople, { waitsForMe } from './ChecklistPeople';
import LastDayDialog from './LastDayDialog';
import LeavingPage from './LeavingPage';
import { dayText, STAFF_KEY } from './staffRoles';
import ViewSwitch, { type View } from './ViewSwitch';

type ViewId = 'mine' | 'people';

const lastDayOf = (p: LeavingPerson) => p.last_day;

/** My own last weeks, and the people who leave: those I lead, everyone for HR and management, and who has left for the IT department. */
export default function StaffLeaving({ me }: { me: StaffMe }) {
  const [params, setParams] = useSearchParams();
  const [adding, setAdding] = useState(false);
  const list = useQuery({ queryKey: [...STAFF_KEY, 'leaving'], queryFn: staffService.leaving, staleTime: 0 });
  const go = (to: { show?: ViewId; person?: string }) => {
    setParams({ tab: 'leaving', ...(to.show && { show: to.show }), ...(to.person && { person: to.person }) });
    window.scrollTo({ top: 0 });
  };

  if (list.isLoading) return <LoadingCards />;
  if (!list.data) {
    return <EmptyState icon={<AlertTriangle size={22} />} title="Could not load this page" text="Check your connection and try again." />;
  }

  const { people, others: staying } = list.data;
  const mine = people.filter(p => p.is_mine);
  const others = people.filter(p => !p.is_mine);
  const everyone = me.sees_records ? 'Everyone who leaves' : me.superadmin ? 'Who has left' : 'People I lead';
  const person = others.find(p => p.staff_id === params.get('person'));
  if (person) {
    return (
      <div className="space-y-5">
        <Button variant="ghost" size="sm" onClick={() => go({ show: 'people' })}><ArrowLeft /> {everyone}</Button>
        <LeavingPage key={person.staff_id} person={person} me={me} />
      </div>
    );
  }

  const count = (leaving: LeavingPerson[]) => leaving.reduce((sum, p) => sum + waitsForMe(p), 0);
  const views: View<ViewId>[] = [
    ...(mine.length ? [{ id: 'mine' as const, label: 'My last weeks', waiting: count(mine) }] : []),
    ...(others.length || me.sees_records || !mine.length ? [{ id: 'people' as const, label: everyone, waiting: count(others) }] : []),
  ];
  const view = views.find(v => v.id === params.get('show'))?.id ?? views[0].id;

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 empty:hidden">
        <ViewSwitch views={views} view={view} label="Who leaves" onChange={show => setParams({ tab: 'leaving', show }, { replace: true })} />
        {view === 'people' && me.hr && (
          <Button className="w-full sm:w-auto sm:ml-auto" onClick={() => setAdding(true)}><Plus /> Someone is leaving</Button>
        )}
      </div>

      {view === 'mine' && mine.map(p => <LeavingPage key={p.staff_id} person={p} me={me} />)}
      {view === 'people' && (
        <ChecklistPeople
          people={others} icon={<DoorOpen size={22} />} severalBodies={me.bodies.length > 1} dayOf={lastDayOf}
          empty={{
            title: 'Nobody is leaving now',
            text: me.sees_records ? 'A checklist starts by itself 30 days before the end date in the staff directory.'
              : me.superadmin ? 'After their last day, people are here so that you can remove them from Slack and Google Drive.'
              : 'People are here from 30 days before their last day.',
          }}
          when={p => p.has_left ? `Has left. Last day: ${dayText(p.last_day)}` : `Last day: ${dayText(p.last_day)}`} finishedText={() => 'Everything is done'}
          onOpen={id => go({ show: 'people', person: id })}
        />
      )}
      {adding && <LastDayDialog people={staying} onSaved={id => { setAdding(false); if (id) go({ show: 'people', person: id }); }} onClose={() => setAdding(false)} />}
    </section>
  );
}
