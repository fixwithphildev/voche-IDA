import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { AlertTriangle, Loader2, Network, Pencil, Plus, Trash2, Users } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '../../components/ui/dialog';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type StaffDepartment, type StaffMe } from '../../services/staffService';
import { DecisionDialog, EmptyState, LoadingCards } from '../Admin/AdminParts';
import { useDialogClasses } from '../Admin/adminUtils';
import PickOne from './PickOne';
import { LINK_KINDS } from './linkKinds';
import { leadChoices, STAFF_KEY } from './staffRoles';

/** The departments of each body. HR and superadmins change them. */
export default function StaffDepartments({ me, onShowPeople }: { me: StaffMe; onShowPeople: (department: StaffDepartment) => void }) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [open, setOpen] = useState<StaffDepartment | 'new' | null>(null);
  const [removing, setRemoving] = useState<StaffDepartment | null>(null);
  const departments = useQuery({ queryKey: [...STAFF_KEY, 'departments'], queryFn: staffService.departments });
  const links = useQuery({ queryKey: [...STAFF_KEY, 'links'], queryFn: staffService.links });
  const remove = useMutation({
    mutationFn: (d: StaffDepartment) => staffService.removeDepartment(d.id),
    onSuccess: (_, d) => { queryClient.invalidateQueries({ queryKey: STAFF_KEY }); toast.success(`${d.name} is removed`); },
    onError: (err) => handleError(err, 'The department could not be removed.'),
    onSettled: () => setRemoving(null),
  });

  const groups = me.bodies
    .map(b => ({ body: b, list: (departments.data ?? []).filter(d => d.org_id === b.org_id) }))
    .filter(g => g.list.length > 0);
  const person = (label: string, name?: string | null) => (
    <div className="flex gap-2">
      <dt className="text-muted-foreground w-24 shrink-0">{label}</dt>
      <dd className="min-w-0 break-words">{name ?? 'None yet'}</dd>
    </div>
  );

  return (
    <section className="space-y-6">
      {me.can_manage_departments && (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm text-muted-foreground max-w-xl">
            The lead and the HR contact are the people who sign the agreements of everyone in the department.
          </p>
          <Button className="w-full sm:w-auto" onClick={() => setOpen('new')}><Plus /> Add a department</Button>
        </div>
      )}

      {departments.isLoading ? (
        <LoadingCards />
      ) : departments.isError ? (
        <EmptyState icon={<AlertTriangle size={22} />} title="Could not load the departments" text="Check your connection and try again." />
      ) : groups.length === 0 ? (
        <EmptyState
          icon={<Network size={22} />}
          title="No departments yet"
          text={me.can_manage_departments ? 'Add the first one with the button above.' : 'HR and the IT department add them.'}
        />
      ) : groups.map(({ body, list }) => (
        <div key={body.org_id} className="space-y-3">
          {me.bodies.length > 1 && <h2 className="text-lg font-semibold">{body.name}</h2>}
          <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {list.map(d => (
              <li key={d.id}>
                <Card className="p-5 h-full flex flex-col gap-3">
                  <h3 className="font-semibold leading-snug break-words">{d.name}</h3>
                  <dl className="text-sm space-y-1">
                    {person('Lead', d.lead_name)}
                    {person('HR contact', d.hr_name)}
                  </dl>
                  <ul className="space-y-1.5 empty:hidden" aria-label={`Drive and Slack of ${d.name}`}>
                    {links.data?.links.filter(l => l.department_id === d.id && (l.kind === 'drive' || l.kind === 'slack')).map(l => {
                      const Icon = LINK_KINDS[l.kind].icon;
                      return (
                        <li key={l.id}>
                          <a href={l.link} target="_blank" rel="noopener noreferrer" className="text-sm text-primary hover:underline flex w-fit items-center gap-1.5 min-h-8 md:min-h-0 break-words">
                            <Icon size={14} className="shrink-0" aria-hidden /> {l.title}
                          </a>
                        </li>
                      );
                    })}
                  </ul>
                  <div className="flex flex-wrap gap-2 mt-auto pt-1">
                    <Button variant="outline" size="sm" onClick={() => onShowPeople(d)} aria-label={`People in ${d.name}: ${d.people_count}`}>
                      <Users /> {d.people_count} {d.people_count === 1 ? 'person' : 'people'}
                    </Button>
                    {me.can_manage_departments && (
                      <>
                        <Button variant="outline" size="sm" onClick={() => setOpen(d)} aria-label={`Change ${d.name}`}><Pencil /> Change</Button>
                        {d.people_count === 0 && (
                          <Button variant="outline" size="sm" onClick={() => setRemoving(d)} aria-label={`Remove ${d.name}`}><Trash2 /> Remove</Button>
                        )}
                      </>
                    )}
                  </div>
                </Card>
              </li>
            ))}
          </ul>
        </div>
      ))}

      {open && <DepartmentDialog key={open === 'new' ? 'new' : open.id} department={open === 'new' ? null : open} me={me} onClose={() => setOpen(null)} />}
      <DecisionDialog
        config={removing && {
          title: `Remove ${removing.name}?`,
          description: "Nobody works there now. Its news, calendar, links and meeting notes are removed with it, and can't be brought back. Its projects stay, without a department.",
          confirmLabel: 'Remove',
          destructive: true,
          reason: 'none',
        }}
        pending={remove.isPending}
        onCancel={() => setRemoving(null)}
        onConfirm={() => { if (removing) remove.mutate(removing); }}
      />
    </section>
  );
}

function DepartmentDialog({ department, me, onClose }: { department: StaffDepartment | null; me: StaffMe; onClose: () => void }) {
  const classes = useDialogClasses();
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const people = useQuery({ queryKey: [...STAFF_KEY, 'people'], queryFn: staffService.people });
  const [orgId, setOrgId] = useState(department?.org_id ?? (me.bodies.length === 1 ? me.bodies[0].org_id : ''));
  const [name, setName] = useState(department?.name ?? '');
  const [leadId, setLeadId] = useState(department?.lead_id ?? '');
  const [hrId, setHrId] = useState(department?.hr_id ?? '');

  const active = (people.data ?? []).filter(p => p.is_active);
  const leads = active.filter(p => !p.org_id || p.org_id === orgId);
  const hr = active.filter(p => p.role === 'hr');

  const save = useMutation({
    mutationFn: () => {
      const values = { name, lead_id: leadId || null, hr_id: hrId || null };
      return department ? staffService.updateDepartment(department.id, values) : staffService.addDepartment({ ...values, org_id: orgId });
    },
    onSuccess: async (saved) => {
      await queryClient.invalidateQueries({ queryKey: STAFF_KEY });
      toast.success(department ? `${saved.name} is up to date` : `${saved.name} is added`);
      onClose();
    },
    onError: (err) => handleError(err, 'The department could not be saved.'),
  });
  const missing = !name.trim() || !orgId;
  const submit = (e: FormEvent) => { e.preventDefault(); if (!missing && !save.isPending) save.mutate(); };

  return (
    <Dialog open onOpenChange={open => { if (!open && !save.isPending) onClose(); }}>
      <DialogContent className={`sm:max-w-[480px] max-h-[90vh] overflow-y-auto border shadow-xl ${classes.content}`}>
        <form onSubmit={submit} className="space-y-4">
          <DialogHeader>
            <DialogTitle className="break-words pr-6">{department ? `Change ${department.name}` : 'Add a department'}</DialogTitle>
            <DialogDescription className={classes.muted}>
              {department ? department.body_name : 'You can choose the lead and the HR contact later.'}
            </DialogDescription>
          </DialogHeader>
          {!department && (
            <PickOne
              id="department-body" label="Body" none="Choose a body" value={orgId} onChange={v => { setOrgId(v); setLeadId(''); }}
              options={me.bodies.map(b => ({ id: b.org_id, name: b.name }))}
            />
          )}
          <div className="space-y-2">
            <Label htmlFor="department-name">Name</Label>
            <Input id="department-name" value={name} onChange={e => setName(e.target.value)} maxLength={100} required autoComplete="off" placeholder="Policy" />
          </div>
          <PickOne
            id="department-lead" label="Lead" none="Nobody yet" value={leadId} onChange={setLeadId}
            options={leadChoices(leads)}
            hint={!orgId ? 'Choose the body first to see its people.' : undefined}
          />
          <PickOne
            id="department-hr" label="HR contact" none="Nobody yet" value={hrId} onChange={setHrId}
            options={hr.map(p => ({ id: p.id, name: p.full_name }))}
            hint={people.data && !hr.length ? 'Nobody has the HR role yet. The IT department gives it under "People and access".' : undefined}
          />
          <DialogFooter className="gap-2">
            <Button type="button" variant="ghost" onClick={onClose} disabled={save.isPending}>Cancel</Button>
            <Button type="submit" disabled={missing || save.isPending || people.isLoading}>
              {save.isPending && <Loader2 className="animate-spin" />} {department ? 'Save' : 'Add'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
