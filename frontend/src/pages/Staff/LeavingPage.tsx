import { useState, type FormEvent, type ReactNode } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { toast } from 'sonner';
import { Award, CalendarDays, Download, Loader2, Lock, Mail } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Checkbox } from '../../components/ui/checkbox';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '../../components/ui/dialog';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { Textarea } from '../../components/ui/textarea';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import {
  staffService, type LeavingList, type LeavingPerson, type LeavingReason, type LeavingStep, type LeavingSurvey, type StaffMe,
} from '../../services/staffService';
import { ToneBadge } from '../Admin/AdminParts';
import { formatDate, useDialogClasses } from '../Admin/adminUtils';
import ChecklistSteps, { Progress } from './ChecklistSteps';
import LastDayDialog from './LastDayDialog';
import PickOne from './PickOne';
import { CONTRACT_TYPES, dayText, LEAVING_REASONS, ONBOARDING_STATES, RATINGS, STAFF_KEY, TASK_STATES } from './staffRoles';

/** Saves something about this person and shows the answer. */
function useSave<T>(call: (values: T) => Promise<LeavingPerson>, failed: string, saved: (person: LeavingPerson) => void) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  return useMutation({
    mutationFn: call,
    onSuccess: person => {
      queryClient.setQueryData<LeavingList>([...STAFF_KEY, 'leaving'], old => old && { ...old, people: old.people.map(p => p.staff_id === person.staff_id ? person : p) });
      saved(person);
    },
    onError: (err) => handleError(err, failed),
    onSettled: () => queryClient.invalidateQueries({ queryKey: STAFF_KEY }),
  });
}

/** Whose move it is, for a step that is still open. */
function whoDoes(step: LeavingStep, p: LeavingPerson, me: StaffMe): string | null {
  switch (step.by) {
    case 'person': return p.is_mine ? null : `${p.full_name} does this`;
    case 'lead': return p.is_lead ? 'You do this, as the lead' : `${p.lead_name ?? 'HR'} does this`;
    case 'hr': return 'HR does this';
    case 'it': return me.superadmin ? 'You do this, as the IT department' : 'The IT department does this';
    default: return 'VOCHE does this by itself';
  }
}

const showSection = (id: string) => {
  const section = document.getElementById(id);
  section?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  section?.focus({ preventScroll: true });
};

/** Someone's last weeks: the steps, the handover, the exit survey, the certificate and the alumni list. */
export default function LeavingPage({ person: p, me }: { person: LeavingPerson; me: StaffMe }) {
  const { handleError } = useErrorHandler();
  const [dialog, setDialog] = useState<'day' | 'certificate' | null>(null);
  const tick = useSave((step: LeavingStep) => staffService.tickLeavingStep(p.staff_id, step.key, !step.done_at), 'This step could not be saved.', saved => {
    if (saved.status === 'finished') toast.success(p.is_mine ? 'That was the last step. Thank you!' : `Everything is done for ${p.full_name}`);
  });
  const download = useMutation({
    mutationFn: () => staffService.saveCertificate(p),
    onError: () => handleError(null, 'The certificate could not be downloaded. Try again.'),
  });
  const state = ONBOARDING_STATES[p.status];
  const onlyIt = !p.is_mine && !p.is_lead && !me.sees_records;

  const place = (step: LeavingStep): ReactNode => {
    const link = 'block text-sm text-primary hover:underline cursor-pointer text-left';
    const below = (id: string, label: string) => <button type="button" className={link} onClick={() => showSection(id)}>{label}</button>;
    switch (step.key) {
      case 'handover': return p.is_mine && below('leaving-handover', 'Write it below');
      case 'handover_checked': return p.is_lead && p.handover && below('leaving-handover', 'Read it below');
      case 'survey': return p.is_mine && below('leaving-survey', 'Answer it below');
      case 'certificate': return p.can_make_certificate && <button type="button" className={link} onClick={() => setDialog('certificate')}>Make it now</button>;
      case 'successor': return me.hr && (
        <span className="flex flex-wrap gap-x-4 gap-y-1">
          <Link to="/staff?tab=departments" className={link}>Open the departments</Link>
          <Link to="/staff?tab=projects" className={link}>Open the projects</Link>
          <Link to="/staff?tab=directory" className={link}>Open the staff directory</Link>
        </span>
      );
      default: return null;
    }
  };

  return (
    <div className="space-y-6">
      <Card className="p-5 flex flex-col gap-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 className="text-lg font-semibold break-words">{p.is_mine ? `Your last day is ${dayText(p.last_day)}` : p.full_name}</h2>
            <p className="text-sm text-muted-foreground break-words">
              {[p.job_title, p.contract_type && CONTRACT_TYPES[p.contract_type], p.department_name, p.body_name ?? 'All bodies', p.lead_name && `Lead: ${p.lead_name}`].filter(Boolean).join(' · ')}
            </p>
            <p className="text-sm text-muted-foreground max-w-2xl">
              {p.is_mine ? 'Thank you for your work. With these steps the others can carry on where you stop. After that day you can\'t open the staff area any more.'
                : p.has_left ? `Has left. The last day was ${dayText(p.last_day)}, and their access to the staff area is off.` : `Last day: ${dayText(p.last_day)}`}
            </p>
          </div>
          <ToneBadge tone={state.tone}>{state.label}</ToneBadge>
        </div>
        <Progress steps={p.steps} />
        <div className="flex flex-wrap gap-2 empty:hidden">
          {p.has_certificate && (
            <Button size="sm" onClick={() => download.mutate()} disabled={download.isPending}>
              {download.isPending ? <Loader2 className="animate-spin" /> : <Download />} Download the certificate
            </Button>
          )}
          {p.can_make_certificate && (
            <Button size="sm" variant="outline" onClick={() => setDialog('certificate')}><Award /> {p.certificate_at ? 'Make the certificate again' : 'Make the certificate'}</Button>
          )}
          {p.can_set_last_day && <Button size="sm" variant="outline" onClick={() => setDialog('day')}><CalendarDays /> Change the last day</Button>}
          {!p.is_mine && p.email && <Button size="sm" variant="outline" asChild><a href={`mailto:${p.email}`}><Mail /> Email</a></Button>}
        </div>
        {p.certificate_at && !onlyIt && (
          <p className="text-sm text-muted-foreground">
            The certificate was made on {formatDate(p.certificate_at, false)}{p.certificate_by_name && ` by ${p.certificate_by_name}`}.
            {p.can_make_certificate && (p.has_left ? " They can't sign in any more, so send it to them yourself." : ` ${p.full_name} can download it here until the last day.`)}
          </p>
        )}
      </Card>

      <div className="space-y-2">
        <ChecklistSteps
          steps={p.steps} idOf={step => step.key} saving={tick.isPending ? tick.variables.key : undefined} onTick={step => tick.mutate(step)}
          whoTicks={step => whoDoes(step, p, me)} doneText={step => step.done_by_name ? `, ticked by ${step.done_by_name}` : step.by === 'voche' ? ', by VOCHE' : ''} place={place}
        />
        {me.hr && <p className="text-sm text-muted-foreground">HR can also tick what others do, for example when a step isn't needed.</p>}
      </div>

      {!onlyIt && (
        <>
          <Handover person={p} />
          <Work person={p} />
          <Survey person={p} me={me} />
          {(p.is_mine || me.hr) && <AlumniBox person={p} />}
        </>
      )}
      {dialog === 'day' && <LastDayDialog person={p} onSaved={() => setDialog(null)} onClose={() => setDialog(null)} />}
      {dialog === 'certificate' && <CertificateDialog person={p} onClose={() => setDialog(null)} />}
    </div>
  );
}

function Section({ id, title, text, children }: { id: string; title: string; text: ReactNode; children: ReactNode }) {
  return (
    <section id={id} tabIndex={-1} aria-labelledby={`${id}-title`} className="scroll-mt-24 outline-none">
      <Card className="p-5 flex flex-col gap-4">
        <div className="space-y-1">
          <h3 id={`${id}-title`} className="font-semibold">{title}</h3>
          <p className="text-sm text-muted-foreground max-w-3xl">{text}</p>
        </div>
        {children}
      </Card>
    </section>
  );
}

function Handover({ person: p }: { person: LeavingPerson }) {
  const [text, setText] = useState(p.handover ?? '');
  const save = useSave((value: string) => staffService.writeHandover(p.staff_id, value), 'The handover could not be saved.', () => toast.success('Your handover is saved. Your lead can read it now'));
  const submit = (e: FormEvent) => { e.preventDefault(); if (text.trim() && !save.isPending) save.mutate(text.trim()); };
  const saved = p.handover_at ? `Saved on ${formatDate(p.handover_at)}.` : '';

  if (!p.is_mine) {
    return (
      <Section id="leaving-handover" title="Handover" text={p.handover ? saved : 'Where the work stands, who takes it over, and where the files are.'}>
        <p className={`text-sm break-words whitespace-pre-line ${p.handover ? '' : 'text-muted-foreground'}`}>{p.handover ?? 'Nothing written yet.'}</p>
      </Section>
    );
  }
  return (
    <Section id="leaving-handover" title="Your handover" text="Your lead, HR and management can read it. You can change it until your last day, and your lead then checks it again.">
      <form onSubmit={submit} className="space-y-3">
        <Label htmlFor="handover-text" className="sr-only">Your handover</Label>
        <Textarea
          id="handover-text" value={text} onChange={e => setText(e.target.value)} maxLength={5000} rows={8}
          placeholder={'What is finished, and what is not?\nWho takes over each part?\nWhere are the files?\nWho should they talk to?'}
        />
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" disabled={!text.trim() || text.trim() === p.handover || save.isPending}>{save.isPending && <Loader2 className="animate-spin" />} Save the handover</Button>
          <p className="text-sm text-muted-foreground">{text.trim() && text.trim() !== (p.handover ?? '') ? 'Not saved yet.' : saved}</p>
        </div>
      </form>
    </Section>
  );
}

function Work({ person: p }: { person: LeavingPerson }) {
  return (
    <div className="grid gap-6 lg:grid-cols-2 items-start">
      <Section
        id="leaving-open" title={`Open tasks (${p.open_tasks.length})`}
        text={p.is_mine ? 'Finish what you can, and say in your handover what happens with the rest.' : 'What is not finished, or done but not confirmed yet.'}
      >
        {p.open_tasks.length === 0 ? <p className="text-sm text-muted-foreground">Nothing is open.</p> : (
          <ul className="space-y-3">
            {p.open_tasks.map(t => (
              <li key={t.id} className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
                <div className="min-w-0 flex-1 basis-48">
                  <Link to={`/staff?tab=tasks&task=${t.id}`} className="text-sm font-medium text-primary hover:underline break-words">{t.title}</Link>
                  <p className="text-sm text-muted-foreground">Due {dayText(t.due_date)}</p>
                </div>
                <ToneBadge tone={t.status === 'done' ? 'amber' : TASK_STATES[t.status].tone}>{t.status === 'done' ? 'Done, not confirmed yet' : TASK_STATES[t.status].label}</ToneBadge>
              </li>
            ))}
          </ul>
        )}
      </Section>
      <Section id="leaving-delivered" title={`Confirmed deliverables (${p.delivered.length})`} text="The certificate lists these. A deliverable is confirmed by the lead or HR, under Tasks.">
        {p.delivered.length === 0 ? <p className="text-sm text-muted-foreground">None yet.</p> : (
          <ul className="list-disc pl-5 space-y-1 text-sm">{p.delivered.map((title, i) => <li key={i} className="break-words">{title}</li>)}</ul>
        )}
      </Section>
    </div>
  );
}

function Survey({ person: p, me }: { person: LeavingPerson; me: StaffMe }) {
  const [changing, setChanging] = useState(false);
  const [reason, setReason] = useState<LeavingReason | ''>(p.survey?.reason ?? '');
  const [rating, setRating] = useState(p.survey?.rating ?? 0);
  const [wentWell, setWentWell] = useState(p.survey?.went_well ?? '');
  const [better, setBetter] = useState(p.survey?.could_be_better ?? '');
  const save = useSave((answers: LeavingSurvey) => staffService.answerSurvey(p.staff_id, answers), 'Your answers could not be saved.', () => {
    setChanging(false);
    toast.success('Thank you. Your answers are with HR');
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (reason && rating && !save.isPending) save.mutate({ reason, rating, went_well: wentWell, could_be_better: better });
  };
  if (!p.is_mine && !me.hr) return null;

  const title = p.is_mine ? 'Your exit survey' : 'Exit survey';
  if (p.survey && !changing) {
    const answer = (question: string, text: string) => (
      <div><dt className="text-sm text-muted-foreground">{question}</dt><dd className="text-sm break-words whitespace-pre-line">{text}</dd></div>
    );
    return (
      <Section id="leaving-survey" title={title} text={<><Lock size={13} className="inline mr-1 -mt-0.5" aria-hidden />{p.is_mine ? 'Only you and HR can read this.' : 'Only the person and HR can read this.'}</>}>
        <dl className="space-y-3">
          {answer('Reason for leaving', LEAVING_REASONS[p.survey.reason])}
          {answer('How it was to work here', `${RATINGS[p.survey.rating - 1]} (${p.survey.rating} of 5)`)}
          {answer('What went well', p.survey.went_well ?? 'No answer')}
          {answer('What could be better', p.survey.could_be_better ?? 'No answer')}
        </dl>
        {p.is_mine && <div><Button variant="outline" size="sm" onClick={() => setChanging(true)}>Change my answers</Button></div>}
      </Section>
    );
  }
  if (!p.is_mine) {
    return <Section id="leaving-survey" title={title} text="Only the person and HR can read this."><p className="text-sm text-muted-foreground">Not answered yet.</p></Section>;
  }
  return (
    <Section id="leaving-survey" title={title} text={<><Lock size={13} className="inline mr-1 -mt-0.5" aria-hidden />Only HR reads your answers, not your lead or management.</>}>
      <form onSubmit={submit} className="space-y-5">
        <div className="max-w-sm">
          <PickOne
            id="survey-reason" label="Why do you leave?" none="Choose a reason" value={reason} onChange={value => setReason(value as LeavingReason | '')}
            options={Object.entries(LEAVING_REASONS).map(([id, name]) => ({ id, name }))}
          />
        </div>
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium mb-2">How was it to work here?</legend>
          <div className="flex flex-wrap gap-2">
            {RATINGS.map((label, i) => (
              <label
                key={label}
                className={`rounded-full border px-4 py-2 text-sm cursor-pointer transition-colors has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-primary-color ${
                  rating === i + 1 ? 'bg-primary-color text-primary-foreground border-primary-color' : 'border-[hsl(var(--border))] hover:bg-muted/40'}`}
              >
                <input type="radio" name="survey-rating" className="sr-only" checked={rating === i + 1} onChange={() => setRating(i + 1)} /> {label}
              </label>
            ))}
          </div>
        </fieldset>
        <div className="space-y-2">
          <Label htmlFor="survey-well">What went well? <span className="font-normal text-muted-foreground">(optional)</span></Label>
          <Textarea id="survey-well" value={wentWell} onChange={e => setWentWell(e.target.value)} maxLength={2000} rows={3} />
        </div>
        <div className="space-y-2">
          <Label htmlFor="survey-better">What could be better? <span className="font-normal text-muted-foreground">(optional)</span></Label>
          <Textarea id="survey-better" value={better} onChange={e => setBetter(e.target.value)} maxLength={2000} rows={3} />
        </div>
        <div className="flex flex-wrap gap-2">
          <Button type="submit" disabled={!reason || !rating || save.isPending}>{save.isPending && <Loader2 className="animate-spin" />} Send to HR</Button>
          {changing && <Button type="button" variant="ghost" onClick={() => setChanging(false)}>Cancel</Button>}
        </div>
      </form>
    </Section>
  );
}

function AlumniBox({ person: p }: { person: LeavingPerson }) {
  const [shown, setShown] = useState(!!p.show_as_alumni);
  const [contact, setContact] = useState(p.contact ?? '');
  const save = useSave((_: void) => staffService.setAlumni(p.staff_id, { show_as_alumni: shown, contact: contact.trim() || null }), 'This could not be saved.', saved =>
    toast.success(saved.show_as_alumni ? `${p.is_mine ? 'You are' : `${p.full_name} is`} in the alumni list after the last day` : 'Saved'));
  const submit = (e: FormEvent) => { e.preventDefault(); if (!save.isPending) save.mutate(); };
  const same = shown === !!p.show_as_alumni && contact.trim() === (p.contact ?? '');
  return (
    <Section
      id="leaving-alumni" title="Alumni"
      text={p.is_mine
        ? 'After your last day, colleagues can find you under Alumni in the staff directory, if you want that. HR can change it for you later.'
        : 'Only change this when they ask you to. Colleagues only see people here who agreed to it.'}
    >
      <form onSubmit={submit} className="space-y-4">
        <div className="flex items-start gap-3">
          <Checkbox id="alumni-shown" checked={shown} onCheckedChange={value => setShown(value === true)} className="mt-0.5" />
          <Label htmlFor="alumni-shown" className="leading-snug cursor-pointer">
            {p.is_mine ? 'Show my name, job title and department to colleagues' : 'Show their name, job title and department to colleagues'}
          </Label>
        </div>
        <div className="space-y-2 max-w-md">
          <Label htmlFor="alumni-contact">How to reach {p.is_mine ? 'you' : 'them'} <span className="font-normal text-muted-foreground">(optional)</span></Label>
          <Input id="alumni-contact" value={contact} onChange={e => setContact(e.target.value)} maxLength={255} aria-describedby="alumni-contact-hint" placeholder="Email address or LinkedIn link" />
          <p id="alumni-contact-hint" className="text-sm text-muted-foreground">HR and management always see it. Colleagues only see it with the box above ticked.</p>
        </div>
        <Button type="submit" variant="outline" disabled={same || save.isPending}>{save.isPending && <Loader2 className="animate-spin" />} Save</Button>
      </form>
    </Section>
  );
}

function CertificateDialog({ person: p, onClose }: { person: LeavingPerson; onClose: () => void }) {
  const classes = useDialogClasses();
  const [jobTitle, setJobTitle] = useState(p.job_title ?? '');
  const [startDate, setStartDate] = useState(p.start_date ?? '');
  const make = useSave((values: { job_title: string; start_date: string }) => staffService.makeCertificate(p.staff_id, values), 'The certificate could not be made.', () => {
    toast.success('The certificate is ready to download');
    onClose();
  });
  const submit = (e: FormEvent) => { e.preventDefault(); if (jobTitle.trim() && startDate && !make.isPending) make.mutate({ job_title: jobTitle.trim(), start_date: startDate }); };
  const toConfirm = p.open_tasks.filter(t => t.kind === 'deliverable' && t.status === 'done').length;

  return (
    <Dialog open onOpenChange={open => { if (!open && !make.isPending) onClose(); }}>
      <DialogContent className={`sm:max-w-[520px] max-h-[90vh] overflow-y-auto border shadow-xl ${classes.content}`}>
        <form onSubmit={submit} className="space-y-4">
          <DialogHeader>
            <DialogTitle className="break-words pr-6">Certificate for {p.full_name}</DialogTitle>
            <DialogDescription className={classes.muted}>
              A PDF with their job title, the first and last day ({dayText(p.last_day)}) and the confirmed deliverables. Your name is under it.
            </DialogDescription>
          </DialogHeader>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-2">
              <Label htmlFor="certificate-title">Job title</Label>
              <Input id="certificate-title" value={jobTitle} onChange={e => setJobTitle(e.target.value)} maxLength={120} placeholder="Policy Officer" />
            </div>
            <div className="space-y-2">
              <Label htmlFor="certificate-start">Start date</Label>
              <Input id="certificate-start" type="date" max={p.last_day} value={startDate} onChange={e => setStartDate(e.target.value)} />
            </div>
          </div>
          <div className="space-y-1.5">
            <p className="text-sm font-medium">Confirmed deliverables ({p.delivered.length})</p>
            {p.delivered.length > 0
              ? <ul className="list-disc pl-5 space-y-1 text-sm">{p.delivered.map((title, i) => <li key={i} className="break-words">{title}</li>)}</ul>
              : <p className={`text-sm ${classes.muted}`}>None, so the certificate has no list.</p>}
          </div>
          {toConfirm > 0 && (
            <p className="text-sm rounded-lg border border-amber-500/40 bg-amber-500/10 p-3">
              {toConfirm === 1 ? '1 deliverable is done but not confirmed yet. It is' : `${toConfirm} deliverables are done but not confirmed yet. They are`} not on the certificate. Confirm first, or make it again later.
            </p>
          )}
          <DialogFooter className="gap-2">
            <Button type="button" variant="ghost" onClick={onClose} disabled={make.isPending}>Cancel</Button>
            <Button type="submit" disabled={!jobTitle.trim() || !startDate || make.isPending}>{make.isPending && <Loader2 className="animate-spin" />} Make the certificate</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
