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
import { staffService, type LearningAbout, type LearningRecord, type LearningValues } from '../../services/staffService';
import { useDialogClasses } from '../Admin/adminUtils';
import { STAFF_KEY, today } from './staffRoles';

/** What I finished: the name of a goal or a course, or none for a training of my own. With a record: change that one. */
export interface Finished { name: string | null; about: LearningAbout; record?: LearningRecord }

export default function LearningDialog({ finished: { name, about, record }, onClose }: { finished: Finished; onClose: () => void }) {
  const classes = useDialogClasses();
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [values, setValues] = useState<LearningValues>({
    title: name ? '' : record?.title ?? '', finished_on: record?.finished_on ?? today(), text: record?.text ?? '', link: record?.link ?? '',
  });
  const change = (changes: Partial<LearningValues>) => setValues(v => ({ ...v, ...changes }));
  const save = useMutation({
    mutationFn: () => {
      const mine = { ...values, link: values.link.trim() };
      return record ? staffService.editLearning(record.id, mine) : staffService.addLearning({ ...mine, ...about });
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: [...STAFF_KEY, 'learning'] });
      toast.success(record ? 'It is up to date' : 'It is on your list. Well done!');
      onClose();
    },
    onError: (err) => handleError(err, 'This could not be saved.'),
  });
  const missing = !values.finished_on || (!name && !values.title.trim());
  const submit = (e: FormEvent) => { e.preventDefault(); if (!missing && !save.isPending) save.mutate(); };
  const optional = <span className={`font-normal ${classes.muted}`}>(optional)</span>;

  return (
    <Dialog open onOpenChange={open => { if (!open && !save.isPending) onClose(); }}>
      <DialogContent className={`sm:max-w-[520px] max-h-[90vh] overflow-y-auto border shadow-xl ${classes.content}`}>
        <form onSubmit={submit} className="space-y-4">
          <DialogHeader>
            <DialogTitle className="break-words pr-6">{name ?? (record ? 'Change the training' : 'Add a training')}</DialogTitle>
            <DialogDescription className={classes.muted}>Your lead, HR and management can see this.</DialogDescription>
          </DialogHeader>
          {!name && (
            <div className="space-y-2">
              <Label htmlFor="learning-title">What you learned</Label>
              <Input id="learning-title" value={values.title} onChange={e => change({ title: e.target.value })} maxLength={200} required autoComplete="off" placeholder="Workshop on grant writing" />
            </div>
          )}
          <div className="space-y-2">
            <Label htmlFor="learning-day">Finished on</Label>
            <Input id="learning-day" type="date" value={values.finished_on} min="2020-01-01" max={today()} onChange={e => change({ finished_on: e.target.value })} required />
          </div>
          <div className="space-y-2">
            <Label htmlFor="learning-text">What you take from it {optional}</Label>
            <Textarea id="learning-text" value={values.text} onChange={e => change({ text: e.target.value })} maxLength={2000} rows={3} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="learning-link">Link to the certificate {optional}</Label>
            <Input id="learning-link" type="url" value={values.link} onChange={e => change({ link: e.target.value })} maxLength={500} placeholder="https://" autoComplete="off" />
          </div>
          <DialogFooter className="gap-2">
            <Button type="button" variant="ghost" onClick={onClose} disabled={save.isPending}>Cancel</Button>
            <Button type="submit" disabled={missing || save.isPending}>{save.isPending && <Loader2 className="animate-spin" />} Save</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
