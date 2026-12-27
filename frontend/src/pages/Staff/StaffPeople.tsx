import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { toast } from 'sonner';
import { AlertTriangle, KeyRound, Pencil, Search, UserPlus, Users } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Input } from '../../components/ui/input';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../../components/ui/select';
import { staffService, type StaffMe, type StaffPerson, type StaffPersonWithCode } from '../../services/staffService';
import { DecisionDialog, EmptyState, LoadingCards, ToneBadge } from '../Admin/AdminParts';
import { timeAgo, useDialogClasses } from '../Admin/adminUtils';
import CodeDialog from './CodeDialog';
import PersonDialog from './PersonDialog';
import { BOARD_PLACES, LOGIN_STATES, ROLES, STAFF_KEY } from './staffRoles';

/** What stands behind someone's name for those who manage people. */
function status(p: StaffPerson): string {
  if (!p.is_active) return 'Access is off';
  if (p.login_state && p.login_state !== 'ready') return LOGIN_STATES[p.login_state];
  return p.last_seen_at ? `Seen ${timeAgo(p.last_seen_at)}` : 'Not signed in yet';
}

/** Everyone for superadmins, HR and management, my own body's people for others. Superadmins change people, HR only makes codes. */
export default function StaffPeople({ me }: { me: StaffMe }) {
  const [params, setParams] = useSearchParams();
  const classes = useDialogClasses();
  const [search, setSearch] = useState('');
  const [open, setOpen] = useState<StaffPerson | 'new' | null>(null);
  const [codeFor, setCodeFor] = useState<StaffPerson | null>(null);
  const [withCode, setWithCode] = useState<StaffPersonWithCode | null>(null);
  const people = useQuery({ queryKey: [...STAFF_KEY, 'people'], queryFn: staffService.people });
  const departments = useQuery({ queryKey: [...STAFF_KEY, 'departments'], queryFn: staffService.departments });
  const ledBy = (p: StaffPerson) => (departments.data ?? []).filter(d => d.lead_id === p.id).map(d => d.name).join(', ');

  const asked = params.get('body');
  const body = me.bodies.some(b => b.org_id === asked) || (asked === 'all-bodies' && me.sees_all_bodies) ? asked! : 'everyone';
  const shown = useMemo(() => {
    const words = search.trim().toLowerCase();
    return (people.data ?? []).filter(p =>
      (body === 'everyone' || (body === 'all-bodies' ? !p.org_id : p.org_id === body))
      && (!words || p.full_name.toLowerCase().includes(words) || !!p.email?.toLowerCase().includes(words)));
  }, [people.data, body, search]);

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <div className="relative w-full sm:w-64">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <Input value={search} onChange={e => setSearch(e.target.value)} placeholder="Search people" aria-label="Search people" className="pl-8" />
        </div>
        {(me.bodies.length > 1 || me.sees_all_bodies) && (
          <Select value={body} onValueChange={v => setParams(v === 'everyone' ? { tab: 'people' } : { tab: 'people', body: v }, { replace: true })}>
            <SelectTrigger className="w-full sm:w-72" aria-label="Body"><SelectValue /></SelectTrigger>
            <SelectContent className={classes.menu}>
              <SelectItem value="everyone" className={`cursor-pointer ${classes.option}`}>Everyone</SelectItem>
              {me.sees_all_bodies && (
                <SelectItem value="all-bodies" className={`cursor-pointer ${classes.option}`}>Superadmins, HR and management</SelectItem>
              )}
              {me.bodies.map(b => (
                <SelectItem key={b.org_id} value={b.org_id} className={`cursor-pointer ${classes.option}`}>{b.name}</SelectItem>
              ))}
            </SelectContent>
          </Select>
        )}
        {me.can_manage_people && (
          <Button className="w-full sm:w-auto sm:ml-auto" onClick={() => setOpen('new')}><UserPlus /> Add a person</Button>
        )}
      </div>

      {people.isLoading ? (
        <LoadingCards />
      ) : people.isError ? (
        <EmptyState icon={<AlertTriangle size={22} />} title="Could not load the people" text="Check your connection and try again." />
      ) : shown.length === 0 ? (
        <EmptyState
          icon={<Users size={22} />}
          title={search ? 'Nobody matches' : 'Nobody here yet'}
          text={search ? 'Try another name or address.' : me.can_manage_people ? 'Add the first person with the button above.' : 'The IT department adds people.'}
        />
      ) : (
        <Card className="divide-y divide-[hsl(var(--border))]">
          {shown.map(p => (
            <div key={p.id} className={`p-4 flex flex-wrap items-center gap-x-4 gap-y-2 ${p.is_active ? '' : 'bg-muted/40'}`}>
              <div className="flex-1 min-w-[200px]">
                <p className="font-medium break-words">
                  {p.full_name}{p.is_me && <span className="text-muted-foreground font-normal"> (you)</span>}
                </p>
                {p.email && <p className="text-sm text-muted-foreground break-all">{p.email}</p>}
                {ledBy(p) && <p className="text-sm text-muted-foreground break-words">Leads {ledBy(p)}</p>}
                {p.board && p.board !== 'no' && <p className="text-sm text-muted-foreground">{BOARD_PLACES[p.board]}</p>}
              </div>
              <div className="flex flex-wrap items-center gap-2 sm:w-64">
                <ToneBadge tone={ROLES[p.role].tone}>{ROLES[p.role].label}</ToneBadge>
                <span className="text-sm">{p.body_name ?? 'All bodies'}</span>
              </div>
              {p.email && (
                <span className="text-sm text-muted-foreground sm:w-36">
                  {status(p)}
                </span>
              )}
              {(me.can_make_codes || me.can_manage_people) && (
                <div className="flex flex-wrap gap-2 sm:w-60 sm:justify-end">
                  {p.can_make_code && (
                    <Button variant="outline" size="sm" onClick={() => setCodeFor(p)} aria-label={`New code for ${p.full_name}`}>
                      <KeyRound /> New code
                    </Button>
                  )}
                  {me.can_manage_people && (
                    <Button variant="outline" size="sm" onClick={() => setOpen(p)} aria-label={`Change ${p.full_name}`}>
                      <Pencil /> Change
                    </Button>
                  )}
                </div>
              )}
            </div>
          ))}
        </Card>
      )}

      {open && (
        <PersonDialog
          key={open === 'new' ? 'new' : open.id}
          person={open === 'new' ? null : open}
          me={me}
          startBody={me.bodies.some(b => b.org_id === body) ? body : ''}
          onCode={setWithCode}
          onClose={() => setOpen(null)}
        />
      )}
      <NewCode person={codeFor} onCode={setWithCode} onClose={() => setCodeFor(null)} />
      {withCode && <CodeDialog person={withCode} onClose={() => setWithCode(null)} />}
    </section>
  );
}

/** Asks first: a new code ends the password they have. */
function NewCode({ person, onCode, onClose }: {
  person: StaffPerson | null; onCode: (person: StaffPersonWithCode) => void; onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const make = useMutation({
    mutationFn: (id: string) => staffService.newCode(id),
    onSuccess: made => {
      queryClient.invalidateQueries({ queryKey: STAFF_KEY });
      onClose();
      onCode(made);
    },
    onError: (err: { message?: unknown }) =>
      toast.error(typeof err?.message === 'string' ? err.message : 'The code could not be made. Try again.'),
  });

  return (
    <DecisionDialog
      config={person && {
        title: `New code for ${person.full_name}?`,
        description: person.login_state === 'ready'
          ? 'Their password stops working now and they are signed out everywhere. With the new code they choose a new password.'
          : 'You get a one-time code to give them. An earlier code stops working.',
        confirmLabel: 'Make the code',
        reason: 'none',
      }}
      pending={make.isPending}
      onCancel={onClose}
      onConfirm={() => { if (person) make.mutate(person.id); }}
    />
  );
}
