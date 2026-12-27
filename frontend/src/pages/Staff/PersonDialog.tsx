import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { Loader2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Checkbox } from '../../components/ui/checkbox';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '../../components/ui/dialog';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../../components/ui/select';
import { Switch } from '../../components/ui/switch';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type BoardPlace, type StaffMe, type StaffPerson, type StaffPersonWithCode, type StaffRole } from '../../services/staffService';
import { useDialogClasses } from '../Admin/adminUtils';
import PickOne from './PickOne';
import { ALL_BODIES_ROLES, BOARD_PLACES, BODY_ROLES, ROLES, shortName, STAFF_KEY } from './staffRoles';

/** Adds someone (no person), or changes their name, role, the departments they lead and their access. Superadmins only. */
export default function PersonDialog({ person, me, startBody = '', onCode, onClose }: {
  person: StaffPerson | null; me: StaffMe; startBody?: string; onCode?: (person: StaffPersonWithCode) => void; onClose: () => void;
}) {
  const classes = useDialogClasses();
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [name, setName] = useState(person?.full_name ?? '');
  const [email, setEmail] = useState('');
  const [role, setRole] = useState<StaffRole>(person?.role ?? 'viewer');
  const [orgId, setOrgId] = useState(startBody);
  const [board, setBoard] = useState<BoardPlace>(person?.board ?? 'no');
  const [active, setActive] = useState(person?.is_active ?? true);
  const [ticked, setTicked] = useState<string[] | null>(null); // null: nothing changed yet
  const departments = useQuery({ queryKey: [...STAFF_KEY, 'departments'], queryFn: staffService.departments });

  const forAllBodies = ALL_BODIES_ROLES.includes(role);
  // Roles for all bodies and roles in one body can't be swapped: the person is added again instead
  const roles = !person ? [...BODY_ROLES, ...ALL_BODIES_ROLES] : person.org_id ? BODY_ROLES : ALL_BODIES_ROLES;
  const bodyId = person ? person.org_id : orgId;
  const offered = (departments.data ?? []).filter(d => d.org_id === bodyId);
  const leadsNow = person ? offered.filter(d => d.lead_id === person.id).map(d => d.id) : [];
  const leads = ticked ?? leadsNow;
  // Also for an admin or editor who leads a department, so that a new role never ends that without a word
  const askLeads = !forAllBodies && (role === 'lead' || leadsNow.length > 0);
  const missing = !name.trim() || (!person && (!email.trim() || (!forAllBodies && !orgId)));

  const save = useMutation({
    mutationFn: (): Promise<StaffPersonWithCode> => person
      ? staffService.updatePerson(person.id, person.is_me ? { full_name: name } : {
          full_name: name, role, is_active: active, board, ...(askLeads && ticked && { leads }),
        })
      : staffService.addPerson({ full_name: name, email: email.trim(), role, board, ...(!forAllBodies && { org_id: orgId }), ...(askLeads && { leads }) }),
    onSuccess: async (saved) => {
      await queryClient.invalidateQueries({ queryKey: STAFF_KEY });
      onClose();
      if (saved.code) onCode?.(saved);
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
                  <Select value={orgId} onValueChange={v => { setOrgId(v); setTicked(null); }}>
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
              {askLeads && bodyId && (
                <fieldset className="space-y-2" aria-describedby="person-leads-hint">
                  <legend className="text-sm font-medium">Departments they lead</legend>
                  {offered.map(d => (
                    <label key={d.id} className="flex items-start gap-2.5 text-sm cursor-pointer py-1">
                      <Checkbox
                        checked={leads.includes(d.id)}
                        onCheckedChange={on => setTicked(on === true ? [...leads, d.id] : leads.filter(id => id !== d.id))}
                        className="mt-0.5"
                      />
                      <span className="min-w-0 break-words">
                        {d.name}
                        {d.lead_id && d.lead_id !== person?.id && (
                          <span className={classes.muted}> ({leads.includes(d.id) ? 'instead of' : 'now led by'} {d.lead_name})</span>
                        )}
                      </span>
                    </label>
                  ))}
                  <p id="person-leads-hint" className={`text-sm ${classes.muted}`}>
                    {departments.data && !offered.length && 'This body has no departments yet. Add one under "Departments". '}
                    For a project team, open each member in the staff directory and choose this person under "Reports to".
                  </p>
                </fieldset>
              )}
              <PickOne
                id="person-board" label="Board room" none="Not on the board" value={board === 'no' ? '' : board}
                onChange={v => setBoard((v || 'no') as BoardPlace)} options={Object.entries(BOARD_PLACES).map(([id, label]) => ({ id, name: label }))}
                hint={board === 'no' ? 'Only for the members of IDA’s board: its papers, minutes and resolutions.'
                  : board === 'reads' ? 'They read the papers, minutes and resolutions of the board.' : 'They read everything there, and they add, change and remove it.'}
              />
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
            <Button type="submit" disabled={missing || save.isPending || (askLeads && departments.isLoading)}>
              {save.isPending && <Loader2 className="animate-spin" />} {person ? 'Save' : 'Add'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
