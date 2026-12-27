import type { ReactNode } from 'react';
import { ExternalLink, Lock, Pencil } from 'lucide-react';
import { Button } from '../../components/ui/button';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '../../components/ui/dialog';
import type { StaffEntry } from '../../services/staffService';
import { ToneBadge } from '../Admin/AdminParts';
import { useDialogClasses } from '../Admin/adminUtils';
import { CONTRACT_TYPES, dayText } from './staffRoles';

export const canEdit = (p: StaffEntry) => p.can_edit_about || p.can_edit_place || p.can_edit_contract;

export function Initials({ name }: { name: string }) {
  const words = name.split(' ').filter(Boolean);
  const letters = `${words[0]?.[0] ?? ''}${words.length > 1 ? words[words.length - 1][0] : ''}`;
  return (
    <span aria-hidden className="shrink-0 w-10 h-10 rounded-full bg-primary-color/10 text-primary-color flex items-center justify-center text-sm font-semibold uppercase">
      {letters}
    </span>
  );
}

/** Everything the directory says about someone. */
export function Details({ person: p, onEdit, onClose }: { person: StaffEntry; onEdit: () => void; onClose: () => void }) {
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
