import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { AlertTriangle, FileSignature, Loader2, Lock, Plus, Search } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Input } from '../../components/ui/input';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../../components/ui/select';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type AgreementRow, type AgreementStatus, type StaffMe } from '../../services/staffService';
import { EmptyState, LoadingCards, ToneBadge } from '../Admin/AdminParts';
import { useDialogClasses } from '../Admin/adminUtils';
import AgreementPage from './AgreementPage';
import { AGREEMENT_STATES, agreementNews, STAFF_KEY } from './staffRoles';

/** Goals and learning agreements: mine, those of the people I lead, and everyone's for HR and management. */
export default function StaffAgreements({ me }: { me: StaffMe }) {
  const [params, setParams] = useSearchParams();
  const openId = params.get('agreement');
  const show = (id: string | null) => {
    setParams({ tab: 'agreements', ...(id && { agreement: id }) });
    window.scrollTo({ top: 0 });
  };

  if (!me.staff_login) {
    return (
      <EmptyState
        icon={<Lock size={22} />}
        title="Agreements are private"
        text="Only the person, their lead, HR and management can open an agreement, so you need your own staff login here. You are signed in with your VOCHE account now."
      />
    );
  }
  return openId
    ? <AgreementPage key={openId} id={openId} me={me} onBack={() => show(null)} />
    : <Overview me={me} onOpen={show} />;
}

function Overview({ me, onOpen }: { me: StaffMe; onOpen: (id: string) => void }) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const list = useQuery({ queryKey: [...STAFF_KEY, 'agreements'], queryFn: staffService.agreements, staleTime: 0 });
  const start = useMutation({
    mutationFn: staffService.startAgreement,
    onSuccess: started => {
      queryClient.invalidateQueries({ queryKey: [...STAFF_KEY, 'agreements'] });
      onOpen(started.id);
    },
    onError: (err) => handleError(err, 'The agreement could not be started.'),
  });

  if (list.isLoading) return <LoadingCards />;
  if (!list.data) {
    return <EmptyState icon={<AlertTriangle size={22} />} title="Could not load the agreements" text="Check your connection and try again." />;
  }
  const mine = list.data.filter(a => a.is_mine);
  const others = list.data.filter(a => !a.is_mine);
  // Once everything is approved, the next goals go in a new agreement
  const isLatestApproved = (a: AgreementRow) =>
    a.status === 'approved' && mine.find(x => x.staff_id === a.staff_id) === a;

  return (
    <section className="space-y-8">
      <div className="space-y-3">
        <h2 className="text-lg font-semibold">My goals and learning agreement</h2>
        <p className="text-sm text-muted-foreground max-w-2xl">
          What you will deliver and learn. You sign it first, then your lead, then HR. Apart from them, only management can read it.
          Once it is approved, the deliverables are your tasks, and your team can see those.
        </p>
        <ul className="grid gap-4 md:grid-cols-2">
          {mine.map(a => (
            <li key={a.id ?? a.staff_id}>
              <Card className="p-5 h-full flex flex-col items-start gap-3">
                <div className="flex flex-wrap items-center gap-2">
                  <ToneBadge tone={AGREEMENT_STATES[a.status].tone}>{AGREEMENT_STATES[a.status].label}</ToneBadge>
                  <span className="text-sm">{[a.job_title, a.body_name].filter(Boolean).join(' · ')}</span>
                </div>
                <p className="text-sm text-muted-foreground">{agreementNews(a)}</p>
                <div className="flex flex-wrap gap-2 mt-auto pt-1">
                  {!a.id ? (
                    <Button onClick={() => start.mutate(a.staff_id)} disabled={start.isPending}>
                      {start.isPending ? <Loader2 className="animate-spin" /> : <Plus />} Start my agreement
                    </Button>
                  ) : (
                    <Button variant={a.status === 'draft' || a.my_turn ? 'default' : 'outline'} onClick={() => onOpen(a.id!)}>
                      {a.status === 'draft' ? 'Continue' : a.my_turn ? 'Edit and sign again' : 'Open'}
                    </Button>
                  )}
                  {isLatestApproved(a) && (
                    <Button variant="outline" onClick={() => start.mutate(a.staff_id)} disabled={start.isPending}>
                      <Plus /> New goals
                    </Button>
                  )}
                </div>
              </Card>
            </li>
          ))}
        </ul>
      </div>
      {others.length > 0 && <Others title={me.sees_records ? 'Everyone' : 'People you lead'} rows={others} severalBodies={me.bodies.length > 1} onOpen={onOpen} />}
    </section>
  );
}

type Filter = 'all' | 'mine' | AgreementStatus;

function Others({ title, rows, severalBodies, onOpen }: {
  title: string; rows: AgreementRow[]; severalBodies: boolean; onOpen: (id: string) => void;
}) {
  const classes = useDialogClasses();
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState<Filter>('all');
  const waiting = rows.filter(a => a.my_turn).length;
  const shown = useMemo(() => {
    const words = search.trim().toLowerCase();
    return rows.filter(a => (filter === 'all' || (filter === 'mine' ? a.my_turn : a.status === filter))
      && (!words || [a.full_name, a.department_name, a.job_title].some(t => t?.toLowerCase().includes(words))));
  }, [rows, search, filter]);
  const option = (value: Filter, label: string, count: number) => (
    <SelectItem key={value} value={value} className={`cursor-pointer ${classes.option}`}>{label} ({count})</SelectItem>
  );

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-lg font-semibold">{title}</h2>
        <p className="text-sm text-muted-foreground">
          {waiting === 0 ? 'Nothing is waiting for you.' : waiting === 1 ? '1 agreement is waiting for you.' : `${waiting} agreements are waiting for you.`}
        </p>
      </div>
      <div className="flex flex-wrap gap-3">
        <div className="relative w-full sm:w-64">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <Input value={search} onChange={e => setSearch(e.target.value)} placeholder="Name or department" aria-label="Search the agreements" className="pl-8" />
        </div>
        <Select value={filter} onValueChange={v => setFilter(v as Filter)}>
          <SelectTrigger className="w-full sm:w-64" aria-label="Status"><SelectValue /></SelectTrigger>
          <SelectContent className={classes.menu}>
            {option('all', 'All', rows.length)}
            {option('mine', 'Waiting for me', waiting)}
            {(Object.keys(AGREEMENT_STATES) as AgreementStatus[]).map(s =>
              option(s, AGREEMENT_STATES[s].label, rows.filter(a => a.status === s).length))}
          </SelectContent>
        </Select>
      </div>

      {shown.length === 0 ? (
        <EmptyState icon={<FileSignature size={22} />} title="Nothing here" text="Try another name or status." />
      ) : (
        <Card className="divide-y divide-[hsl(var(--border))]">
          {shown.map(a => (
            <div key={a.id ?? a.staff_id} className="p-4 flex flex-wrap items-center gap-x-4 gap-y-2">
              <div className="flex-1 min-w-[200px]">
                <p className="font-medium break-words">{a.full_name}</p>
                <p className="text-sm text-muted-foreground break-words">
                  {[a.department_name ?? 'No department', severalBodies && (a.body_name ?? 'All bodies')].filter(Boolean).join(' · ')}
                </p>
              </div>
              <div className="w-full sm:w-72 space-y-1">
                <ToneBadge tone={AGREEMENT_STATES[a.status].tone}>{AGREEMENT_STATES[a.status].label}</ToneBadge>
                <p className="text-sm text-muted-foreground break-words">{agreementNews(a)}</p>
              </div>
              <div className="sm:w-32 sm:text-right">
                {a.can_open && a.id && (
                  <Button variant={a.my_turn ? 'default' : 'outline'} size="sm" onClick={() => onOpen(a.id!)} aria-label={`Open the agreement of ${a.full_name}`}>
                    {a.my_turn ? 'Read and sign' : 'Open'}
                  </Button>
                )}
              </div>
            </div>
          ))}
        </Card>
      )}
    </div>
  );
}
