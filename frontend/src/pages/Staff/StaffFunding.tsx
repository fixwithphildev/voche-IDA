import { useMemo, useState, type ReactNode } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { AlertTriangle, HandCoins, Plus, Search } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Checkbox } from '../../components/ui/checkbox';
import { Input } from '../../components/ui/input';
import { staffService, type FundingCall, type StaffMe } from '../../services/staffService';
import { EmptyState, LoadingCards, ToneBadge } from '../Admin/AdminParts';
import FundingBoard from './FundingBoard';
import FundingDialog from './FundingDialog';
import FundingPage from './FundingPage';
import { deadlineNews, GROUPS, SHOWN_GROUPS, STAGES, whichDeadline } from './fundingStages';
import ImportFlow from './ImportFlow';
import PickOne from './PickOne';
import { dayText, shortName, STAFF_KEY } from './staffRoles';
import ViewSwitch, { type View } from './ViewSwitch';

type ViewId = 'deadline' | 'stage' | 'import';

/** The calls for proposals each body looks at: by deadline, or by stage. */
export default function StaffFunding({ me }: { me: StaffMe }) {
  const [params, setParams] = useSearchParams();
  const [adding, setAdding] = useState(false);
  const [search, setSearch] = useState('');
  const [bodyId, setBodyId] = useState('');
  const [onlyMine, setOnlyMine] = useState(false);
  const list = useQuery({ queryKey: [...STAFF_KEY, 'fundraising'], queryFn: staffService.fundraising, staleTime: 0 });
  const shown = useMemo(() => {
    const words = search.trim().toLowerCase();
    return (list.data?.calls ?? []).filter(c =>
      (!bodyId || c.org_id === bodyId) && (!onlyMine || c.is_mine)
      && (!words || [c.title, c.funder, c.call_ref, c.coordinator, c.partners, ...c.people.map(p => p.full_name)].some(text => text?.toLowerCase().includes(words))));
  }, [list.data, search, bodyId, onlyMine]);

  if (list.isLoading) return <LoadingCards />;
  if (!list.data) return <EmptyState icon={<AlertTriangle size={22} />} title="Could not load the fundraising list" text="Check your connection and try again." />;

  const { calls, people, can_import } = list.data;
  const views: View<ViewId>[] = [
    { id: 'deadline', label: 'By deadline' }, { id: 'stage', label: 'By stage' },
    ...(can_import.length ? [{ id: 'import' as const, label: 'Import a list' }] : []),
  ];
  const view = views.find(v => v.id === params.get('show'))?.id ?? 'deadline';
  const go = (show: ViewId, call?: string) => {
    setParams({ tab: 'fundraising', ...(show !== 'deadline' && { show }), ...(call && { call }) }, { replace: !call });
    if (call) window.scrollTo({ top: 0 });
  };
  const callId = params.get('call');
  if (callId) return <FundingPage key={callId} call={calls.find(c => c.id === callId)} people={people} severalBodies={me.bodies.length > 1} onBack={() => go(view)} />;

  const severalBodies = me.bodies.length > 1;
  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <ViewSwitch views={views} view={view} label="How to show the calls" onChange={show => go(show)} />
        {view !== 'import' && <Button className="w-full sm:w-auto" onClick={() => setAdding(true)}><Plus /> Add a call</Button>}
      </div>

      {view === 'import' ? (
        <ImportFlow
          names={['fundraising']} bodies={me.bodies.filter(b => can_import.includes(b.org_id))}
          title="Import a fundraising list" intro="Bring in the list your team kept in a sheet."
          warning="Everyone in this body sees the calls, and nobody gets an email about this."
          afterwards={<div><Button onClick={() => go('deadline')}>See the calls</Button></div>}
        />
      ) : calls.length === 0 ? (
        <EmptyState
          icon={<HandCoins size={22} />} title="No calls yet"
          text="Add a call for proposals that could be right for your body. Its focal points see the deadline in their calendar."
        />
      ) : (
        <>
          <div className="flex flex-wrap items-end gap-3">
            <div className="relative w-full sm:w-72">
              <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" aria-hidden />
              <Input value={search} onChange={e => setSearch(e.target.value)} placeholder="Search by title, funder or person" aria-label="Search the calls" className="pl-9" />
            </div>
            {severalBodies && (
              <div className="w-full sm:w-56">
                <PickOne id="funding-body" label="Body" none="All bodies" value={bodyId} onChange={setBodyId} options={me.bodies.map(b => ({ id: b.org_id, name: shortName(b) }))} />
              </div>
            )}
            <label className="flex items-center gap-2.5 text-sm cursor-pointer min-h-9">
              <Checkbox checked={onlyMine} onCheckedChange={on => setOnlyMine(on === true)} /> Only those I look after
            </label>
          </div>
          {shown.length === 0 ? <EmptyState icon={<Search size={22} />} title="No calls found" text="Try other words, or take the filters away." />
            : view === 'stage' ? <FundingBoard calls={shown} severalBodies={severalBodies} />
            : <ByDeadline calls={shown} severalBodies={severalBodies} onOpen={id => go('deadline', id)} />}
        </>
      )}
      {adding && <FundingDialog bodies={me.bodies} people={people} startWith={bodyId} onSaved={c => go(view, c.id)} onClose={() => setAdding(false)} />}
    </section>
  );
}

function ByDeadline({ calls, severalBodies, onOpen }: { calls: FundingCall[]; severalBodies: boolean; onOpen: (id: string) => void }) {
  const groupOf = (c: FundingCall) => GROUPS.find(g => g.has(c))!.id;
  return (
    <div className="space-y-8">
      {SHOWN_GROUPS.map(group => ({ group, list: calls.filter(c => groupOf(c) === group.id) })).filter(g => g.list.length > 0).map(({ group, list }) => {
        const rows = (
          <Card className="p-0 gap-0 overflow-hidden">
            <ul className="divide-y divide-[hsl(var(--border))]">
              {list.map(c => <li key={c.id}><Row call={c} severalBodies={severalBodies} onOpen={() => onOpen(c.id)} /></li>)}
            </ul>
          </Card>
        );
        const title: ReactNode = <>{group.title} <span className="font-normal text-muted-foreground">({list.length})</span></>;
        return group.closed ? (
          <details key={group.id} className="space-y-3">
            <summary className="cursor-pointer text-lg font-semibold w-fit">{title}</summary>
            {rows}
          </details>
        ) : (
          <div key={group.id} className="space-y-3">
            <div>
              <h2 className="text-lg font-semibold">{title}</h2>
              {group.text && <p className="text-sm text-muted-foreground">{group.text}</p>}
            </div>
            {rows}
          </div>
        );
      })}
    </div>
  );
}

/** The whole row opens the call. */
function Row({ call: c, severalBodies, onOpen }: { call: FundingCall; severalBodies: boolean; onOpen: () => void }) {
  const [news, stage] = [deadlineNews(c), STAGES[c.stage]];
  return (
    <div className="relative p-4 grid gap-x-5 gap-y-2.5 md:grid-cols-[9.5rem_minmax(0,1fr)_11.5rem_9rem] md:items-start transition-colors hover:bg-muted/40">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm md:flex-col md:items-start">
        <span className="font-medium">{dayText(c.next_deadline) || <span className="font-normal text-muted-foreground">No date</span>}</span>
        {news && <ToneBadge tone={news.tone}>{news.text}</ToneBadge>}
        {whichDeadline(c) && <span className="text-muted-foreground">{whichDeadline(c)}</span>}
      </div>
      <div className="min-w-0 space-y-0.5">
        <button type="button" onClick={onOpen} className="text-left font-semibold leading-snug break-words cursor-pointer hover:text-primary-color after:absolute after:inset-0">{c.title}</button>
        <p className="text-sm text-muted-foreground break-words">{[severalBodies && c.body_name, c.funder, c.call_ref].filter(Boolean).join(' · ')}</p>
      </div>
      <div><ToneBadge tone={stage.tone}>{stage.label}</ToneBadge></div>
      <p className="text-sm break-words">
        <span className="text-muted-foreground md:sr-only">Focal point: </span>
        {c.people.map(p => p.full_name).join(', ') || <span className="text-muted-foreground">Nobody yet</span>}
      </p>
    </div>
  );
}
