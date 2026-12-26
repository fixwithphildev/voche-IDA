import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { Loader2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '../../components/ui/dialog';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { Textarea } from '../../components/ui/textarea';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type ContractType, type StaffDepartment, type StaffDetails, type StaffEntry, type StaffMe } from '../../services/staffService';
import { useDialogClasses } from '../Admin/adminUtils';
import PersonDialog from './PersonDialog';
import PickOne from './PickOne';
import { CONTRACT_TYPES, leadChoices, ROLES, STAFF_KEY, today } from './staffRoles';

/**
 * Three groups, each shown only to those who may change it: about (the person and HR), place (HR and
 * superadmins) and contract (HR). Only the shown groups are sent, or the server refuses all of it.
 */
export default function EditDetails({ person: p, me, departments, onClose }: {
  person: StaffEntry; me: StaffMe; departments: StaffDepartment[]; onClose: () => void;
}) {
  const classes = useDialogClasses();
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const people = useQuery({ queryKey: [...STAFF_KEY, 'people'], queryFn: staffService.people, enabled: p.can_edit_place });
  const [form, setForm] = useState({
    job_title: p.job_title ?? '', department_id: p.department_id ?? '', reports_to: p.reports_to ?? '',
    pronouns: p.pronouns ?? '', location: p.location ?? '', working_days: p.working_days ?? '',
    responsibilities: p.responsibilities ?? '', skills: p.skills.join(', '), profile_link: p.profile_link ?? '',
    contract_type: p.contract?.contract_type ?? '', weekly_hours: p.contract?.weekly_hours?.toString() ?? '',
    start_date: p.contract?.start_date ?? '', end_date: p.contract?.end_date ?? '',
  });
  const [changingRole, setChangingRole] = useState(false);
  const access = people.data?.find(x => x.id === p.id);
  type Name = keyof typeof form;
  const set = (name: Name) => (value: string) => setForm(f => ({ ...f, [name]: value }));
  const text = (name: Name) => ({ id: `details-${name}`, value: form[name], onChange: (e: { target: { value: string } }) => set(name)(e.target.value) });

  // HR and superadmins have no body of their own, so they can be placed in any department
  const myDepartments = departments.filter(d => p.all_bodies || d.org_id === p.org_id);
  const leads = (people.data ?? []).filter(x => x.is_active && x.email !== p.email && (p.all_bodies || !x.org_id || x.org_id === p.org_id));

  const save = useMutation({
    mutationFn: () => {
      const details: StaffDetails = {
        ...(p.can_edit_place && {
          job_title: form.job_title, department_id: form.department_id || null, reports_to: form.reports_to || null,
        }),
        ...(p.can_edit_about && {
          pronouns: form.pronouns, location: form.location, working_days: form.working_days, responsibilities: form.responsibilities,
          skills: form.skills.split(',').map(s => s.trim()).filter(Boolean), profile_link: form.profile_link,
        }),
        ...(p.can_edit_contract && {
          contract_type: (form.contract_type || null) as ContractType | null, weekly_hours: form.weekly_hours ? Number(form.weekly_hours) : null,
          start_date: form.start_date || null, end_date: form.end_date || null,
        }),
      };
      return staffService.updateDetails(p.id, details);
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: STAFF_KEY });
      toast.success(p.is_me ? 'Your details are up to date' : `${p.full_name} is up to date`);
      onClose();
    },
    onError: (err) => handleError(err, 'The details could not be saved.'),
  });
  const submit = (e: FormEvent) => { e.preventDefault(); if (!save.isPending) save.mutate(); };
  const group = 'space-y-4 border-t border-[hsl(var(--border))] pt-4';

  return (
    <>
    <Dialog open onOpenChange={open => { if (!open && !save.isPending) onClose(); }}>
      <DialogContent className={`sm:max-w-[560px] max-h-[90vh] overflow-y-auto border shadow-xl ${classes.content}`}>
        <form onSubmit={submit} className="space-y-5">
          <DialogHeader>
            <DialogTitle className="break-words pr-6">{p.is_me ? 'My details' : p.full_name}</DialogTitle>
            <DialogDescription className={classes.muted}>
              {p.is_me && !p.can_edit_place
                ? 'Your colleagues see this in the directory. HR changes your job title, department and contract.'
                : 'Colleagues see this in the directory, except the contract.'}
            </DialogDescription>
          </DialogHeader>

          {p.can_edit_place && (
            <div className={group}>
              {access && me.can_manage_people && !p.is_me && (
                <div className="flex items-center justify-between gap-4 rounded-lg border border-[hsl(var(--border))] p-3">
                  <p className="text-sm min-w-0"><span className={classes.muted}>Role in the staff area:</span> {ROLES[access.role].label}</p>
                  <Button type="button" variant="outline" size="sm" onClick={() => setChangingRole(true)}>Change role</Button>
                </div>
              )}
              <div className="space-y-2">
                <Label htmlFor="details-job_title">Job title</Label>
                <Input {...text('job_title')} maxLength={120} placeholder="Policy Officer" />
              </div>
              <PickOne
                id="details-department" label="Department" none="No department" value={form.department_id} onChange={set('department_id')}
                options={myDepartments.map(d => ({ id: d.id, name: p.all_bodies ? `${d.name} (${d.body_name})` : d.name }))}
                hint={myDepartments.length ? undefined : 'This body has no departments yet. Add one under "Departments".'}
              />
              <PickOne
                id="details-lead" label="Reports to" none="The department's lead" value={form.reports_to} onChange={set('reports_to')}
                options={leadChoices(leads)}
                hint="Only choose someone if it is not the department's lead."
              />
            </div>
          )}

          {p.can_edit_about && (
            <div className={group}>
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-2">
                  <Label htmlFor="details-location">Location</Label>
                  <Input {...text('location')} maxLength={120} placeholder="Copenhagen, Denmark" />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="details-pronouns">Pronouns</Label>
                  <Input {...text('pronouns')} maxLength={40} />
                </div>
              </div>
              <div className="space-y-2">
                <Label htmlFor="details-working_days">Working days</Label>
                <Input {...text('working_days')} maxLength={120} placeholder="Monday to Wednesday" />
              </div>
              <div className="space-y-2">
                <Label htmlFor="details-responsibilities">What {p.is_me ? 'you look' : 'they look'} after</Label>
                <Textarea {...text('responsibilities')} maxLength={1000} rows={3} />
              </div>
              <div className="space-y-2">
                <Label htmlFor="details-skills">Skills</Label>
                <Input {...text('skills')} aria-describedby="skills-hint" placeholder="Writing, French, Excel" />
                <p id="skills-hint" className={`text-sm ${classes.muted}`}>Up to five, with a comma between them.</p>
              </div>
              <div className="space-y-2">
                <Label htmlFor="details-profile_link">LinkedIn or CV link</Label>
                <Input {...text('profile_link')} type="url" maxLength={255} placeholder="https://" />
              </div>
            </div>
          )}

          {p.can_edit_contract && (
            <div className={group}>
              <p className={`text-sm ${classes.muted}`}>Contract: only {p.is_me ? 'you, your' : 'this person, their'} lead, HR and management see this part.</p>
              <div className="grid gap-4 sm:grid-cols-2">
                <PickOne
                  id="details-contract" label="Type" none="Not filled in" value={form.contract_type} onChange={set('contract_type')}
                  options={Object.entries(CONTRACT_TYPES).map(([id, name]) => ({ id, name }))}
                />
                <div className="space-y-2">
                  <Label htmlFor="details-weekly_hours">Hours a week</Label>
                  <Input {...text('weekly_hours')} type="number" min={0.5} max={80} step={0.5} />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="details-start_date">Start date</Label>
                  <Input {...text('start_date')} type="date" aria-describedby="details-start_date-hint" />
                  <p id="details-start_date-hint" className={`text-sm ${classes.muted}`}>Their onboarding checklist starts by itself if this is less than 30 days ago.</p>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="details-end_date">End date</Label>
                  <Input {...text('end_date')} type="date" min={form.start_date || undefined} aria-describedby="details-end_date-hint" />
                  <p id="details-end_date-hint" className={`text-sm ${classes.muted}`}>
                    {form.end_date && form.end_date < today()
                      ? 'This day is over, so they can\'t sign in any more once you save.'
                      : 'Their last day. Their access to the staff area ends by itself after it.'}
                  </p>
                </div>
              </div>
            </div>
          )}

          <DialogFooter className="gap-2">
            <Button type="button" variant="ghost" onClick={onClose} disabled={save.isPending}>Cancel</Button>
            <Button type="submit" disabled={save.isPending || (p.can_edit_place && people.isLoading)}>
              {save.isPending && <Loader2 className="animate-spin" />} Save
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
    {changingRole && access && <PersonDialog person={access} me={me} onClose={() => setChangingRole(false)} />}
    </>
  );
}
