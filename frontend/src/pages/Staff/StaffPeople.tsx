import { useMemo, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { toast } from 'sonner';
import { AlertTriangle, KeyRound, Loader2, Pencil, Search, UserPlus, Users } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '../../components/ui/dialog';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../../components/ui/select';
import { Switch } from '../../components/ui/switch';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type StaffMe, type StaffPerson, type StaffPersonWithCode, type StaffRole } from '../../services/staffService';
import { DecisionDialog, EmptyState, LoadingCards, ToneBadge } from '../Admin/AdminParts';
import { timeAgo, useDialogClasses } from '../Admin/adminUtils';
import CodeDialog from './CodeDialog';
import { ALL_BODIES_ROLES, BODY_ROLES, LOGIN_STATES, ROLES, shortName, STAFF_KEY } from './staffRoles';

/** What stands behind someone's name for those who manage people. */
function status(p: StaffPerson): string {
  if (!p.is_active) return 'Access is off';
  if (p.login_state && p.login_state !== 'ready') return LOGIN_STATES[p.login_state];
  return p.last_seen_at ? `Seen ${timeAgo(p.last_seen_at)}` : 'Not signed in yet';
}

/** Everyone for superadmins and HR, my own body's people for others. Superadmins change people, HR only makes codes. */
export default function StaffPeople({ me }: { me: StaffMe }) {
  const [params, setParams] = useSearchParams();
  const classes = useDialogClasses();
  const [search, setSearch] = useState('');
  const [open, setOpen] = useState<StaffPerson | 'new' | null>(null);
  const [codeFor, setCodeFor] = useState<StaffPerson | null>(null);
  const [withCode, setWithCode] = useState<StaffPersonWithCode | null>(null);
  const people = useQuery({ queryKey: [...STAFF_KEY, 'people'], queryFn: staffService.people });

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
                <SelectItem value="all-bodies" className={`cursor-pointer ${classes.option}`}>Superadmins and HR</SelectItem>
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
                <div className="flex flex-wrap gap-2 sm:w-56 sm:justify-end">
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

function PersonDialog({ person, me, startBody, onCode, onClose }: {
  person: StaffPerson | null; me: StaffMe; startBody: string; onCode: (person: StaffPersonWithCode) => void; onClose: () => void;
}) {
  const classes = useDialogClasses();
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [name, setName] = useState(person?.full_name ?? '');
  const [email, setEmail] = useState('');
  const [role, setRole] = useState<StaffRole>(person?.role ?? 'viewer');
  const [orgId, setOrgId] = useState(startBody);
  const [active, setActive] = useState(person?.is_active ?? true);

  const forAllBodies = ALL_BODIES_ROLES.includes(role);
  // Roles for all bodies and roles in one body can't be swapped: the person is added again instead
  const roles = !person ? [...BODY_ROLES, ...ALL_BODIES_ROLES] : person.org_id ? BODY_ROLES : ALL_BODIES_ROLES;
  const missing = !name.trim() || (!person && (!email.trim() || (!forAllBodies && !orgId)));

  const save = useMutation({
    mutationFn: (): Promise<StaffPersonWithCode> => person
      ? staffService.updatePerson(person.id, person.is_me ? { full_name: name } : { full_name: name, role, is_active: active })
      : staffService.addPerson({ full_name: name, email: email.trim(), role, ...(!forAllBodies && { org_id: orgId }) }),
    onSuccess: async (saved) => {
      await queryClient.invalidateQueries({ queryKey: STAFF_KEY });
      onClose();
      if (saved.code) onCode(saved);
      else toast.success(person ? `${saved.full_name} is up to date` : `${saved.full_name} is added, and signs in with the password they already have`);
    },
    onError: (err) => handleError(err, 'This could not be saved.'),
  });
  const submit = (e: FormEvent) => { e.preventDefault(); if (!missing && !save.isPending) save.mutate(); };

  return (
    <Dialog open onOpenChange={open => { if (!open && !save.isPending) onClose(); }}>
      <DialogContent className={`sm:max-w-[480px] max-h-[90vh] overflow-y-auto border shadow-xl ${classes.content}`}>
        <form onSubmit={submit} className="space-y-4">
          <DialogHeader>
            <DialogTitle>{person ? `Change ${person.full_name}` : 'Add a person'}</DialogTitle>
            <DialogDescription className={classes.muted}>
              {person
                ? `${person.email} · ${person.body_name ?? 'All bodies'}`
                : 'You get a one-time code to give them. With it they choose their own password.'}
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-2">
            <Label htmlFor="person-name">Full name</Label>
            <Input id="person-name" value={name} onChange={e => setName(e.target.value)} maxLength={255} required autoComplete="off" />
          </div>
          {!person && (
            <div className="space-y-2">
              <Label htmlFor="person-email">Company email address</Label>
              <Input id="person-email" type="email" value={email} onChange={e => setEmail(e.target.value)} maxLength={255} required
                autoComplete="off" placeholder="name.ida@gmail.com" />
            </div>
          )}

          {person?.is_me ? (
            <p className={`text-sm ${classes.muted}`}>You can't change your own role or access. Another superadmin can.</p>
          ) : (
            <>
              <div className="space-y-2">
                <Label htmlFor="person-role">Role</Label>
                <Select value={role} onValueChange={v => setRole(v as StaffRole)}>
                  <SelectTrigger id="person-role" className="w-full"><SelectValue /></SelectTrigger>
                  <SelectContent className={classes.menu}>
                    {roles.map(r => (
                      <SelectItem key={r} value={r} className={`cursor-pointer ${classes.option}`}>{ROLES[r].label}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <p className={`text-sm ${classes.muted}`}>{ROLES[role].does}</p>
              </div>
              {!person && !forAllBodies && (
                <div className="space-y-2">
                  <Label htmlFor="person-body">Body</Label>
                  <Select value={orgId} onValueChange={setOrgId}>
                    <SelectTrigger id="person-body" className="w-full"><SelectValue placeholder="Choose a body" /></SelectTrigger>
                    <SelectContent className={classes.menu}>
                      {me.bodies.map(b => (
                        <SelectItem key={b.org_id} value={b.org_id} className={`cursor-pointer ${classes.option}`}>
                          {b.short_name ? `${b.name} (${shortName(b)})` : b.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
              )}
              {person && (
                <div className="flex items-center justify-between gap-4 rounded-lg border border-[hsl(var(--border))] p-3">
                  <div>
                    <p id="person-access" className="text-sm font-medium">Access to the staff area</p>
                    <p className={`text-sm ${classes.muted}`}>
                      {active ? 'On' : 'Off. They keep their normal VOCHE account.'}
                    </p>
                  </div>
                  <Switch checked={active} onCheckedChange={setActive} aria-labelledby="person-access" />
                </div>
              )}
            </>
          )}

          <DialogFooter className="gap-2">
            <Button type="button" variant="ghost" onClick={onClose} disabled={save.isPending}>Cancel</Button>
            <Button type="submit" disabled={missing || save.isPending}>
              {save.isPending && <Loader2 className="animate-spin" />} {person ? 'Save' : 'Add'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
