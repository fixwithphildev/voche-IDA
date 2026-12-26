import { useMemo, useState, type ReactNode } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { AlertTriangle, ExternalLink, Lock, MapPin, Pencil, Search, Users } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '../../components/ui/dialog';
import { Input } from '../../components/ui/input';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../../components/ui/select';
import { staffService, type StaffEntry, type StaffMe } from '../../services/staffService';
import { EmptyState, LoadingCards, ToneBadge } from '../Admin/AdminParts';
import { useDialogClasses } from '../Admin/adminUtils';
import EditDetails from './EditDetails';
import StaffAlumni from './StaffAlumni';
import StaffImport from './StaffImport';
import { CONTRACT_TYPES, dayText, STAFF_KEY } from './staffRoles';
import ViewSwitch, { type View } from './ViewSwitch';

type DirectoryView = 'now' | 'alumni' | 'import';

const canEdit = (p: StaffEntry) => p.can_edit_about || p.can_edit_place || p.can_edit_contract;

/** Who works here, and who did. HR brings in their lists here too. */
export default function StaffDirectory({ me }: { me: StaffMe }) {
  const [params, setParams] = useSearchParams();
  const views: View<DirectoryView>[] = [
    { id: 'now', label: 'Working here now' }, { id: 'alumni', label: 'Alumni' }, ...(me.hr ? [{ id: 'import' as const, label: 'Import lists' }] : []),
  ];
  const view = views.find(v => v.id === params.get('show'))?.id ?? 'now';
  return (
    <div className="space-y-6">
      <div className="flex">
        <ViewSwitch
          views={views} view={view} label="Parts of the directory"
          onChange={show => setParams({ tab: 'directory', ...(show !== 'now' && { show }) }, { replace: true })}
        />
      </div>
      {view === 'alumni' ? <StaffAlumni me={me} /> : view === 'import' ? <StaffImport me={me} /> : <People me={me} />}
    </div>
  );
}

/** Who works where: everyone for superadmins, HR and management, my own bodies' people for others. */
function People({ me }: { me: StaffMe }) {
  const [params, setParams] = useSearchParams();
  const classes = useDialogClasses();
  const [search, setSearch] = useState('');
  const [openId, setOpenId] = useState<string | null>(null);
  const [editing, setEditing] = useState<StaffEntry | null>(null);
  const directory = useQuery({ queryKey: [...STAFF_KEY, 'directory'], queryFn: staffService.directory });
  const departments = useQuery({ queryKey: [...STAFF_KEY, 'departments'], queryFn: staffService.departments });

  const body = me.bodies.find(b => b.org_id === params.get('body'))?.org_id ?? 'everyone';
  const offered = (departments.data ?? []).filter(d => body === 'everyone' || d.org_id === body);
  const asked = params.get('department');
  const department = asked === 'none' || offered.some(d => d.id === asked) ? asked! : 'all';
  const filter = (changes: Record<string, string>) => {
    const next = { body, department, ...changes };
    setParams({
      tab: 'directory',
      ...(next.body !== 'everyone' && { body: next.body }),
      ...(next.department !== 'all' && { department: next.department }),
    }, { replace: true });
  };

  const shown = useMemo(() => {
    const words = search.trim().toLowerCase();
    return (directory.data ?? []).filter(p =>
      (body === 'everyone' || p.org_id === body)
      && (department === 'all' || (department === 'none' ? !p.department_id : p.department_id === department))
      && (!words || [p.full_name, p.job_title, p.department_name, p.location, ...p.skills].some(t => t?.toLowerCase().includes(words))));
  }, [directory.data, body, department, search]);
  const open = directory.data?.find(p => p.id === openId) ?? null;
  const severalBodies = me.bodies.length > 1;

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <div className="relative w-full sm:w-64">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <Input value={search} onChange={e => setSearch(e.target.value)} placeholder="Name, job title or skill" aria-label="Search the directory" className="pl-8" />
        </div>
        {severalBodies && (
          <Select value={body} onValueChange={v => filter({ body: v, department: 'all' })}>
            <SelectTrigger className="w-full sm:w-64" aria-label="Body"><SelectValue /></SelectTrigger>
            <SelectContent className={classes.menu}>
              <SelectItem value="everyone" className={`cursor-pointer ${classes.option}`}>All bodies</SelectItem>
              {me.bodies.map(b => (
                <SelectItem key={b.org_id} value={b.org_id} className={`cursor-pointer ${classes.option}`}>{b.name}</SelectItem>
              ))}
            </SelectContent>
          </Select>
        )}
        {offered.length > 0 && (
          <Select value={department} onValueChange={v => filter({ department: v })}>
            <SelectTrigger className="w-full sm:w-64" aria-label="Department"><SelectValue /></SelectTrigger>
            <SelectContent className={classes.menu}>
              <SelectItem value="all" className={`cursor-pointer ${classes.option}`}>All departments</SelectItem>
              {offered.map(d => (
                <SelectItem key={d.id} value={d.id} className={`cursor-pointer ${classes.option}`}>
                  {severalBodies && body === 'everyone' ? `${d.name} (${d.body_name})` : d.name}
                </SelectItem>
              ))}
              <SelectItem value="none" className={`cursor-pointer ${classes.option}`}>Not in a department</SelectItem>
            </SelectContent>
          </Select>
        )}
      </div>

      {directory.isLoading ? (
        <LoadingCards />
      ) : directory.isError ? (
        <EmptyState icon={<AlertTriangle size={22} />} title="Could not load the directory" text="Check your connection and try again." />
      ) : shown.length === 0 ? (
        <EmptyState
          icon={<Users size={22} />}
          title={directory.data?.length ? 'Nobody matches' : 'Nobody here yet'}
          text={directory.data?.length ? 'Try another name, body or department.' : 'The IT department adds people under "People and access".'}
        />
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {shown.map(p => (
            <li key={p.id}>
              <Card className="p-5 h-full flex flex-col gap-3">
                <div className="flex items-start gap-3 min-w-0">
                  <Initials name={p.full_name} />
                  <div className="min-w-0">
                    <h2 className="font-semibold leading-snug break-words">
                      {p.full_name}{p.is_me && <span className="text-muted-foreground font-normal"> (you)</span>}
                    </h2>
                    <p className="text-sm text-muted-foreground break-words">{p.job_title || 'No job title yet'}</p>
                  </div>
                </div>
                <dl className="text-sm space-y-1">
                  {severalBodies && <Line label="Body">{p.body_name ?? 'All bodies'}</Line>}
                  <Line label="Department">{p.department_name ?? 'None yet'}</Line>
                  <Line label="Lead">{p.lead_name ?? 'None yet'}</Line>
                </dl>
                {p.location && (
                  <p className="text-sm text-muted-foreground flex items-center gap-1.5 min-w-0">
                    <MapPin size={14} className="shrink-0" aria-hidden /> <span className="break-words min-w-0">{p.location}</span>
                  </p>
                )}
                <div className="flex flex-wrap gap-2 mt-auto pt-1">
                  <Button variant="outline" size="sm" onClick={() => setOpenId(p.id)} aria-label={`Details of ${p.full_name}`}>Details</Button>
                  {canEdit(p) && (
                    <Button variant="outline" size="sm" onClick={() => setEditing(p)} aria-label={p.is_me ? 'Edit my details' : `Edit ${p.full_name}`}>
                      <Pencil /> {p.is_me ? 'Edit my details' : 'Edit'}
                    </Button>
                  )}
                </div>
              </Card>
            </li>
          ))}
        </ul>
      )}

      {open && <Details person={open} onEdit={() => { setOpenId(null); setEditing(open); }} onClose={() => setOpenId(null)} />}
      {editing && <EditDetails key={editing.id} person={editing} me={me} departments={departments.data ?? []} onClose={() => setEditing(null)} />}
    </section>
  );
}

function Initials({ name }: { name: string }) {
  const words = name.split(' ').filter(Boolean);
  const letters = `${words[0]?.[0] ?? ''}${words.length > 1 ? words[words.length - 1][0] : ''}`;
  return (
    <span aria-hidden className="shrink-0 w-10 h-10 rounded-full bg-primary-color/10 text-primary-color flex items-center justify-center text-sm font-semibold uppercase">
      {letters}
    </span>
  );
}

function Line({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex gap-2">
      <dt className="text-muted-foreground w-24 shrink-0">{label}</dt>
      <dd className="min-w-0 break-words">{children}</dd>
    </div>
  );
}

function Details({ person: p, onEdit, onClose }: { person: StaffEntry; onEdit: () => void; onClose: () => void }) {
  const classes = useDialogClasses();
  const contract = p.contract;
  const field = (label: string, value: ReactNode) => (
    <div className="flex flex-col sm:flex-row gap-x-3">
      <dt className={`text-sm sm:w-36 shrink-0 ${classes.muted}`}>{label}</dt>
      <dd className="text-sm min-w-0 break-words whitespace-pre-line">{value || <span className={classes.muted}>Not filled in</span>}</dd>
    </div>
  );

  return (
    <Dialog open onOpenChange={open => { if (!open) onClose(); }}>
      <DialogContent className={`sm:max-w-[560px] max-h-[90vh] overflow-y-auto border shadow-xl ${classes.content}`}>
        <DialogHeader>
          <DialogTitle className="break-words pr-6">
            {p.full_name}{p.pronouns && <span className={`text-sm font-normal ${classes.muted}`}> ({p.pronouns})</span>}
          </DialogTitle>
          <DialogDescription className={classes.muted}>
            {[p.job_title, p.body_name ?? 'All bodies'].filter(Boolean).join(' · ')}
          </DialogDescription>
        </DialogHeader>

        <dl className="space-y-2.5">
          {field('Department', p.department_name)}
          {field('Lead', p.lead_name)}
          {field('HR contact', p.hr_name)}
          {p.email && field('Email', <a href={`mailto:${p.email}`} className="text-primary hover:underline break-all">{p.email}</a>)}
          {field('Looks after', p.responsibilities)}
          {field('Location', p.location)}
          {field('Working days', p.working_days)}
          {field('Skills', p.skills.length > 0 && (
            <span className="flex flex-wrap gap-1.5">{p.skills.map(s => <ToneBadge key={s} tone="gray">{s}</ToneBadge>)}</span>
          ))}
          {field('LinkedIn or CV', p.profile_link && (
            <a href={p.profile_link} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline inline-flex items-center gap-1 break-all">
              Open <ExternalLink size={13} aria-hidden />
            </a>
          ))}
        </dl>

        {contract && (
          <section className="rounded-lg border border-[hsl(var(--border))] p-4 space-y-2.5" aria-labelledby="contract-title">
            <h3 id="contract-title" className="text-sm font-semibold flex items-center gap-2"><Lock size={14} aria-hidden /> Contract</h3>
            <p className={`text-xs ${classes.muted}`}>
              {p.is_me ? 'Only you, your lead, HR and management can see this.' : `Only ${p.full_name}, their lead, HR and management can see this.`}
            </p>
            <dl className="space-y-2.5">
              {field('Type', contract.contract_type && CONTRACT_TYPES[contract.contract_type])}
              {field('Hours a week', contract.weekly_hours)}
              {field('Start date', dayText(contract.start_date))}
              {field('End date', dayText(contract.end_date))}
            </dl>
          </section>
        )}

        <DialogFooter className="gap-2">
          <Button type="button" variant="ghost" onClick={onClose}>Close</Button>
          {canEdit(p) && <Button type="button" onClick={onEdit}><Pencil /> {p.is_me ? 'Edit my details' : 'Edit'}</Button>}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
