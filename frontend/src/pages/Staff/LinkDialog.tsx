import { useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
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
import { staffService, type LinkKind, type LinkValues, type NewsAudience, type StaffLink } from '../../services/staffService';
import { useDialogClasses } from '../Admin/adminUtils';
import KindPicker from './KindPicker';
import { ALL_LINK_KINDS, LINK_KINDS } from './linkKinds';
import PickOne from './PickOne';
import { alsoSees, audienceChoices, audienceKey, newsFor, STAFF_KEY } from './staffRoles';

/** Add a link, or change it. What it is and who sees it stay the same. */
export default function LinkDialog({ link, audiences, canAddPolicies, onClose }: {
  link: StaffLink | null; audiences: NewsAudience[]; canAddPolicies: boolean; onClose: () => void;
}) {
  const classes = useDialogClasses();
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const kinds = ALL_LINK_KINDS.filter(k => canAddPolicies || k !== 'policy');
  const [kind, setKind] = useState<LinkKind>(link?.kind ?? 'drive');
  const [seenBy, setSeenBy] = useState(audiences.length === 1 ? audienceKey(audiences[0]) : '');
  const [values, setValues] = useState<LinkValues>({
    title: link?.title ?? '', text: link?.text ?? '', link: link?.link ?? '', version: link?.version ?? '', dated: link?.dated ?? '',
  });
  const change = (changes: Partial<LinkValues>) => setValues(v => ({ ...v, ...changes }));
  const audience = audiences.find(a => audienceKey(a) === seenBy);
  const isPolicy = kind === 'policy';

  const save = useMutation({
    mutationFn: () => {
      const mine = { ...values, link: values.link.trim(), dated: values.dated || null };
      return link ? staffService.editLink(link.id, mine)
        : staffService.addLink({ ...mine, kind, org_id: audience?.org_id ?? null, department_id: audience?.department_id ?? null });
    },
    onSuccess: async (saved) => {
      await queryClient.invalidateQueries({ queryKey: [...STAFF_KEY, 'links'] });
      toast.success(link ? `${saved.title} is up to date` : `${saved.title} is added`);
      onClose();
    },
    onError: (err) => handleError(err, 'The link could not be saved.'),
  });
  const missing = !values.title.trim() || !values.link.trim() || (!link && !audience) || (isPolicy && !values.dated);
  const submit = (e: FormEvent) => { e.preventDefault(); if (!missing && !save.isPending) save.mutate(); };
  const optional = <span className={`font-normal ${classes.muted}`}>(optional)</span>;

  return (
    <Dialog open onOpenChange={open => { if (!open && !save.isPending) onClose(); }}>
      <DialogContent className={`sm:max-w-[560px] max-h-[90vh] overflow-y-auto border shadow-xl ${classes.content}`}>
        <form onSubmit={submit} className="space-y-4">
          <DialogHeader>
            <DialogTitle className="break-words pr-6">{link ? `Change ${link.title}` : 'Add a link'}</DialogTitle>
            <DialogDescription className={classes.muted}>
              {link ? `For ${newsFor(link, true)}. To add it for others, remove it and add it again.` : 'VOCHE only keeps the link. Never write a password here.'}
            </DialogDescription>
          </DialogHeader>
          {!link && (
            <>
              <div className="space-y-2">
                <KindPicker name="link-kind" kinds={kinds} about={LINK_KINDS} kind={kind} onChange={setKind} />
                <p className={`text-sm ${classes.muted}`} aria-live="polite">{LINK_KINDS[kind].hint}</p>
              </div>
              <PickOne
                id="link-audience" label="For" none="Choose who sees it" value={seenBy} onChange={setSeenBy}
                options={audienceChoices(audiences)} hint={audience && alsoSees(audience)}
              />
            </>
          )}
          <div className="space-y-2">
            <Label htmlFor="link-title">Name</Label>
            <Input id="link-title" value={values.title} onChange={e => change({ title: e.target.value })} maxLength={200} required autoComplete="off" />
          </div>
          <div className="space-y-2">
            <Label htmlFor="link-link">Link</Label>
            <Input id="link-link" type="url" value={values.link} onChange={e => change({ link: e.target.value })} maxLength={500} required placeholder="https://" autoComplete="off" />
          </div>
          {isPolicy && (
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-2 min-w-0">
                <Label htmlFor="link-dated">Date of this version</Label>
                <Input id="link-dated" type="date" value={values.dated ?? ''} min="2020-01-01" max="2100-12-31" onChange={e => change({ dated: e.target.value })} required />
              </div>
              <div className="space-y-2 min-w-0">
                <Label htmlFor="link-version">Version {optional}</Label>
                <Input id="link-version" value={values.version} onChange={e => change({ version: e.target.value })} maxLength={50} placeholder="1.0" autoComplete="off" />
              </div>
            </div>
          )}
          <div className="space-y-2">
            <Label htmlFor="link-text">What it is for {optional}</Label>
            <Textarea id="link-text" value={values.text} onChange={e => change({ text: e.target.value })} maxLength={500} rows={2} />
          </div>
          <DialogFooter className="gap-2">
            <Button type="button" variant="ghost" onClick={onClose} disabled={save.isPending}>Cancel</Button>
            <Button type="submit" disabled={missing || save.isPending}>{save.isPending && <Loader2 className="animate-spin" />} {link ? 'Save' : 'Add'}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
