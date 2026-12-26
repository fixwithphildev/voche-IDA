import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { AlertTriangle, ClipboardCheck, Loader2, Pencil, Plus, Trash2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '../../components/ui/dialog';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../../components/ui/select';
import { Textarea } from '../../components/ui/textarea';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type OnboardingStep, type StaffMe, type StaffRole, type StepTickedBy } from '../../services/staffService';
import { DecisionDialog, EmptyState, LoadingCards } from '../Admin/AdminParts';
import { useDialogClasses } from '../Admin/adminUtils';
import PickOne from './PickOne';
import { ALL_BODIES_ROLES, BODY_ROLES, ROLES, shortName, STAFF_KEY, TICKED_BY } from './staffRoles';

const when = (days: number) => days === 0 ? 'On the first day' : days === 1 ? 'Within 1 day' : `Within ${days} days`;
const forWhom = (s: OnboardingStep) =>
  [s.body_name ?? (s.role ? null : 'Everyone'), s.department_name, s.role && `Only the role ${ROLES[s.role].label}`].filter(Boolean).join(' · ');

/** What everyone who starts goes through. HR and superadmins change it, management reads it. */
export default function OnboardingSteps({ me }: { me: StaffMe }) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [open, setOpen] = useState<OnboardingStep | 'new' | null>(null);
  const [removing, setRemoving] = useState<OnboardingStep | null>(null);
  const steps = useQuery({ queryKey: [...STAFF_KEY, 'steps'], queryFn: staffService.steps });
  const mayChange = me.hr || me.superadmin;
  const remove = useMutation({
    mutationFn: (s: OnboardingStep) => staffService.removeStep(s.id),
    onSuccess: async () => { await queryClient.invalidateQueries({ queryKey: STAFF_KEY }); toast.success('The step is removed'); },
    onError: (err) => handleError(err, 'The step could not be removed.'),
    onSettled: () => setRemoving(null),
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted-foreground max-w-2xl">
          Everyone who starts gets the steps that fit their body, department and role. What you change here also changes for those who are still busy with their checklist.
        </p>
        {mayChange && <Button className="w-full sm:w-auto" onClick={() => setOpen('new')}><Plus /> Add a step</Button>}
      </div>

      {steps.isLoading ? <LoadingCards /> : !steps.data ? (
        <EmptyState icon={<AlertTriangle size={22} />} title="Could not load the steps" text="Check your connection and try again." />
      ) : steps.data.length === 0 ? (
        <EmptyState icon={<ClipboardCheck size={22} />} title="No steps yet" text="Without steps nobody gets a checklist." />
      ) : (
        <Card className="divide-y divide-[hsl(var(--border))]">
          {steps.data.map(s => (
            <div key={s.id} className="p-4 flex flex-wrap items-center gap-x-4 gap-y-2">
              <div className="flex-1 min-w-[220px]">
                <p className="font-medium break-words">{s.title}</p>
                {s.details && <p className="text-sm text-muted-foreground break-words whitespace-pre-line">{s.details}</p>}
                {s.link && <a href={s.link} target="_blank" rel="noopener noreferrer" className="text-sm text-primary hover:underline break-all">{s.link}</a>}
              </div>
              <div className="w-full sm:w-64 text-sm text-muted-foreground">
                <p>{when(s.days)}</p>
                <p className="break-words">{forWhom(s)}</p>
                <p className="break-words">Ticked by: {TICKED_BY[s.ticked_by]}</p>
              </div>
              {mayChange && (
                <div className="flex gap-2">
                  <Button variant="outline" size="sm" onClick={() => setOpen(s)} aria-label={`Change: ${s.title}`}><Pencil /> Change</Button>
                  <Button variant="outline" size="sm" onClick={() => setRemoving(s)} aria-label={`Remove: ${s.title}`} title="Remove"><Trash2 /></Button>
                </div>
              )}
            </div>
          ))}
        </Card>
      )}

      {open && <StepDialog key={open === 'new' ? 'new' : open.id} step={open === 'new' ? null : open} me={me} onClose={() => setOpen(null)} />}
      <DecisionDialog
        config={removing && {
          title: 'Remove this step?',
          description: `"${removing.title}" goes off every checklist where it is not ticked yet. Those who ticked it keep it.`,
          confirmLabel: 'Remove', destructive: true, reason: 'none',
        }}
        pending={remove.isPending} onCancel={() => setRemoving(null)} onConfirm={() => { if (removing) remove.mutate(removing); }}
      />
    </div>
  );
}

function StepDialog({ step, me, onClose }: { step: OnboardingStep | null; me: StaffMe; onClose: () => void }) {
  const classes = useDialogClasses();
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const departments = useQuery({ queryKey: [...STAFF_KEY, 'departments'], queryFn: staffService.departments });
  const [title, setTitle] = useState(step?.title ?? '');
  const [details, setDetails] = useState(step?.details ?? '');
  const [link, setLink] = useState(step?.link ?? '');
  const [days, setDays] = useState(String(step?.days ?? 7));
  const [orgId, setOrgId] = useState(step?.org_id ?? '');
  const [departmentId, setDepartmentId] = useState(step?.department_id ?? '');
  const [role, setRole] = useState<string>(step?.role ?? '');
  const [tickedBy, setTickedBy] = useState<StepTickedBy>(step?.ticked_by ?? 'person');
  const choices = (departments.data ?? []).filter(d => d.org_id === orgId);

  const save = useMutation({
    mutationFn: () => {
      const values = {
        title, details, link: link.trim(), days: Number(days), org_id: orgId || null, department_id: departmentId || null,
        role: (role || null) as StaffRole | null, ticked_by: tickedBy,
      };
      return step ? staffService.editStep(step.id, values) : staffService.addStep(values);
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: STAFF_KEY });
      toast.success(step ? 'The step is up to date' : 'The step is added');
      onClose();
    },
    onError: (err) => handleError(err, 'The step could not be saved.'),
  });
  // Until the departments are there, saving would lose the one that is chosen
  const missing = !title.trim() || days === '' || departments.isLoading;
  const submit = (e: FormEvent) => { e.preventDefault(); if (!missing && !save.isPending) save.mutate(); };

  return (
    <Dialog open onOpenChange={open => { if (!open && !save.isPending) onClose(); }}>
      <DialogContent className={`sm:max-w-[520px] max-h-[90vh] overflow-y-auto border shadow-xl ${classes.content}`}>
        <form onSubmit={submit} className="space-y-4">
          <DialogHeader>
            <DialogTitle>{step ? 'Change the step' : 'Add a step'}</DialogTitle>
            <DialogDescription className={classes.muted}>Write it for the new colleague: they are the one who reads it.</DialogDescription>
          </DialogHeader>
          <div className="space-y-2">
            <Label htmlFor="step-title">What has to be done</Label>
            <Input id="step-title" value={title} onChange={e => setTitle(e.target.value)} maxLength={200} required autoComplete="off" />
          </div>
          <div className="space-y-2">
            <Label htmlFor="step-details">How <span className={`font-normal ${classes.muted}`}>(optional)</span></Label>
            <Textarea id="step-details" value={details} onChange={e => setDetails(e.target.value)} maxLength={1000} rows={3} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="step-link">Link <span className={`font-normal ${classes.muted}`}>(optional)</span></Label>
            <Input id="step-link" type="url" value={link} onChange={e => setLink(e.target.value)} maxLength={500} placeholder="https://" autoComplete="off" />
          </div>
          <div className="space-y-2">
            <Label htmlFor="step-days">Due how many days after the start date</Label>
            <Input id="step-days" type="number" min={0} max={365} step={1} value={days} onChange={e => setDays(e.target.value)} required className="w-28" />
          </div>
          <div className="space-y-2">
            <Label htmlFor="step-ticked-by">Who ticks it</Label>
            <Select value={tickedBy} onValueChange={v => setTickedBy(v as StepTickedBy)}>
              <SelectTrigger id="step-ticked-by" className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent className={classes.menu}>
                {(Object.keys(TICKED_BY) as StepTickedBy[]).map(by => (
                  <SelectItem key={by} value={by} className={`cursor-pointer ${classes.option}`}>{TICKED_BY[by]}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <PickOne
            id="step-body" label="For which body" none="Every body" value={orgId} onChange={v => { setOrgId(v); setDepartmentId(''); }}
            options={me.bodies.map(b => ({ id: b.org_id, name: shortName(b) }))}
          />
          {orgId && (
            <PickOne
              id="step-department" label="For which department" none="Every department" value={departmentId} onChange={setDepartmentId}
              options={choices.map(d => ({ id: d.id, name: d.name }))}
              hint={departments.data && !choices.length ? 'This body has no departments yet.' : undefined}
            />
          )}
          <PickOne
            id="step-role" label="For which role" none="Every role" value={role} onChange={setRole}
            options={[...BODY_ROLES, ...ALL_BODIES_ROLES].map(r => ({ id: r, name: ROLES[r].label }))}
          />
          <DialogFooter className="gap-2">
            <Button type="button" variant="ghost" onClick={onClose} disabled={save.isPending}>Cancel</Button>
            <Button type="submit" disabled={missing || save.isPending}>
              {save.isPending && <Loader2 className="animate-spin" />} {step ? 'Save' : 'Add'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
