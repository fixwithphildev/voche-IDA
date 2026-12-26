import { useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { Loader2, X } from 'lucide-react';
import { Button } from '../../components/ui/button';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '../../components/ui/dialog';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { Textarea } from '../../components/ui/textarea';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type FundingCall, type FundingChoice, type FundingStage, type FundingValues, type StaffBody } from '../../services/staffService';
import { useDialogClasses } from '../Admin/adminUtils';
import { ALL_STAGES, STAGES } from './fundingStages';
import PickOne from './PickOne';
import { STAFF_KEY } from './staffRoles';

const DATES = { type: 'date', min: '2020-01-01', max: '2100-12-31' };

/** Adds a call for proposals, or changes one. Its stage has a place of its own on the page. */
export default function FundingDialog({ call, bodies = [], people, startWith = '', onSaved, onClose }: {
  call?: FundingCall; bodies?: StaffBody[]; people: FundingChoice[]; startWith?: string; onSaved?: (call: FundingCall) => void; onClose: () => void;
}) {
  const classes = useDialogClasses();
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const meAt = (body: string) => people.filter(p => p.is_me && p.org_id === body).map(p => p.staff_id);
  const firstBody = call?.org_id ?? (bodies.length === 1 ? bodies[0].org_id : startWith);
  const [bodyId, setBodyId] = useState(firstBody);
  const [stage, setStage] = useState<FundingStage>('available');
  const [values, setValues] = useState<FundingValues>({
    funder: call?.funder ?? '', title: call?.title ?? '', call_ref: call?.call_ref ?? '', deadline: call?.deadline ?? '', second_deadline: call?.second_deadline ?? '',
    people: call ? call.people.map(p => p.staff_id) : meAt(firstBody), budget: call?.budget ?? '', coordinator: call?.coordinator ?? '', partners: call?.partners ?? '',
    work_packages: call?.work_packages ?? '', link: call?.link ?? '', proposal_link: call?.proposal_link ?? '', notes: call?.notes ?? '',
  });
  const change = (changes: Partial<FundingValues>) => setValues(v => ({ ...v, ...changes }));
  // Someone who works for another body by now can stay a focal point
  const names = new Map([...(call?.people ?? []), ...people].map(p => [p.staff_id, p.full_name]));
  const choices = people.filter(p => p.org_id === bodyId && !values.people.includes(p.staff_id));

  const save = useMutation({
    mutationFn: () => {
      const all = {
        ...values, link: values.link.trim(), proposal_link: values.proposal_link.trim(), deadline: values.deadline || null, second_deadline: values.second_deadline || null,
      };
      return call ? staffService.editFundingCall(call.id, all) : staffService.addFundingCall({ ...all, org_id: bodyId, stage });
    },
    onSuccess: async saved => {
      await queryClient.invalidateQueries({ queryKey: STAFF_KEY });
      toast.success(call ? 'The call is up to date' : 'The call is on the list');
      onClose();
      onSaved?.(saved);
    },
    onError: (err) => handleError(err, 'The call could not be saved.'),
  });
  const wrongOrder = !!values.second_deadline && (!values.deadline || values.second_deadline <= values.deadline);
  const missing = !values.title.trim() || !values.funder.trim() || !bodyId || wrongOrder;
  const submit = (e: FormEvent) => { e.preventDefault(); if (!missing && !save.isPending) save.mutate(); };
  const hint = `text-sm ${classes.muted}`;

  return (
    <Dialog open onOpenChange={open => { if (!open && !save.isPending) onClose(); }}>
      <DialogContent className={`sm:max-w-[640px] max-h-[90vh] overflow-y-auto border shadow-xl ${classes.content}`}>
        <form onSubmit={submit} className="space-y-4">
          <DialogHeader>
            <DialogTitle>{call ? 'Change the call' : 'Add a call'}</DialogTitle>
            <DialogDescription className={classes.muted}>
              Everyone who works for {call ? call.body_name : 'the body'} can see it. Only the title and the funder are needed, and you can add the rest later.
            </DialogDescription>
          </DialogHeader>

          {!call && bodies.length > 1 && (
            <PickOne
              id="call-body" label="For which body" none="Choose a body" value={bodyId} options={bodies.map(b => ({ id: b.org_id, name: b.name }))}
              onChange={id => { setBodyId(id); change({ people: meAt(id) }); }}
            />
          )}
          <div className="space-y-2">
            <Label htmlFor="call-title">Title of the call</Label>
            <Input id="call-title" value={values.title} onChange={e => change({ title: e.target.value })} maxLength={300} required autoComplete="off" />
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-2 min-w-0">
              <Label htmlFor="call-funder">Funder</Label>
              <Input id="call-funder" value={values.funder} onChange={e => change({ funder: e.target.value })} maxLength={200} required autoComplete="off" />
            </div>
            <div className="space-y-2 min-w-0">
              <Label htmlFor="call-ref">Call ID</Label>
              <Input id="call-ref" value={values.call_ref} onChange={e => change({ call_ref: e.target.value })} maxLength={120} autoComplete="off" />
            </div>
          </div>
          <div className="space-y-2">
            <Label htmlFor="call-link">Link to the call</Label>
            <Input id="call-link" type="url" value={values.link} onChange={e => change({ link: e.target.value })} maxLength={2000} placeholder="https://" autoComplete="off" />
          </div>

          <div className="space-y-2">
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2 min-w-0">
                <Label htmlFor="call-deadline">Deadline</Label>
                <Input id="call-deadline" {...DATES} value={values.deadline ?? ''} onChange={e => change({ deadline: e.target.value })} />
              </div>
              <div className="space-y-2 min-w-0">
                <Label htmlFor="call-second">Second deadline</Label>
                <Input id="call-second" {...DATES} value={values.second_deadline ?? ''} onChange={e => change({ second_deadline: e.target.value })} aria-describedby="call-second-hint" />
              </div>
            </div>
            <p id="call-second-hint" className={wrongOrder ? 'text-sm text-destructive' : hint} role={wrongOrder ? 'alert' : undefined}>
              {wrongOrder ? 'The second deadline has to be after the first.' : 'The second one is only for calls that ask for a short proposal first.'}
            </p>
          </div>

          <div className="space-y-2">
            <PickOne
              id="call-people" label="Focal points" none={!bodyId ? 'Choose the body first' : choices.length ? 'Add someone' : 'Nobody else works for this body'} value=""
              onChange={id => { if (id) change({ people: [...values.people, id] }); }} options={choices.map(p => ({ id: p.staff_id, name: p.is_me ? `${p.full_name} (me)` : p.full_name }))}
              hint="They look after the call, and see its deadlines in their calendar."
            />
            {values.people.length > 0 && (
              <ul className="flex flex-wrap gap-2" aria-label="Focal points">
                {values.people.map(id => (
                  <li key={id} className="flex items-center gap-1 rounded-full border border-[hsl(var(--border))] pl-3 pr-1 py-0.5 text-sm">
                    <span className="break-words min-w-0">{names.get(id)}</span>
                    <Button type="button" variant="ghost" size="icon" className="size-7 rounded-full" aria-label={`Take ${names.get(id)} out`} onClick={() => change({ people: values.people.filter(p => p !== id) })}><X /></Button>
                  </li>
                ))}
              </ul>
            )}
          </div>
          {!call && (
            <PickOne
              id="call-stage" label="Stage" none={STAGES.available.label} value={stage === 'available' ? '' : stage} onChange={s => setStage((s || 'available') as FundingStage)}
              options={ALL_STAGES.filter(s => s !== 'available').map(s => ({ id: s, name: STAGES[s].label }))} hint={STAGES[stage].hint}
            />
          )}

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-2 min-w-0">
              <Label htmlFor="call-budget">Expected budget</Label>
              <Input id="call-budget" value={values.budget} onChange={e => change({ budget: e.target.value })} maxLength={200} autoComplete="off" />
            </div>
            <div className="space-y-2 min-w-0">
              <Label htmlFor="call-wps">Work packages</Label>
              <Input id="call-wps" value={values.work_packages} onChange={e => change({ work_packages: e.target.value })} maxLength={300} placeholder="WP2, WP4" autoComplete="off" />
            </div>
          </div>
          <div className="space-y-2">
            <Label htmlFor="call-coordinator">Coordinator</Label>
            <Input id="call-coordinator" value={values.coordinator} onChange={e => change({ coordinator: e.target.value })} maxLength={500} autoComplete="off" aria-describedby="call-coordinator-hint" />
            <p id="call-coordinator-hint" className={hint}>The organisation that leads the proposal.</p>
          </div>
          <div className="space-y-2">
            <Label htmlFor="call-partners">Partners</Label>
            <Textarea id="call-partners" value={values.partners} onChange={e => change({ partners: e.target.value })} maxLength={2000} rows={2} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="call-proposal">Link to our proposal</Label>
            <Input id="call-proposal" type="url" value={values.proposal_link} onChange={e => change({ proposal_link: e.target.value })} maxLength={2000} placeholder="https://" autoComplete="off" />
          </div>
          <div className="space-y-2">
            <Label htmlFor="call-notes">Notes</Label>
            <Textarea id="call-notes" value={values.notes} onChange={e => change({ notes: e.target.value })} maxLength={2000} rows={3} />
          </div>

          <DialogFooter className="gap-2">
            <Button type="button" variant="ghost" onClick={onClose} disabled={save.isPending}>Cancel</Button>
            <Button type="submit" disabled={missing || save.isPending}>{save.isPending && <Loader2 className="animate-spin" />} {call ? 'Save' : 'Add'}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
