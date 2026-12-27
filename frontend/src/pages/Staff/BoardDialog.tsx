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
import { staffService, type BoardItem, type BoardKind, type BoardOutcome, type BoardValues } from '../../services/staffService';
import { useDialogClasses } from '../Admin/adminUtils';
import { ALL_BOARD_KINDS, BOARD_KINDS, OUTCOMES } from './boardKinds';
import KindPicker from './KindPicker';
import PickOne from './PickOne';
import { STAFF_KEY, today } from './staffRoles';

/** Add a paper, minutes or a resolution, or change one. What kind it is stays the same. */
export default function BoardDialog({ item, onClose }: { item: BoardItem | null; onClose: () => void }) {
  const classes = useDialogClasses();
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [kind, setKind] = useState<BoardKind>(item?.kind ?? 'paper');
  const [values, setValues] = useState<BoardValues>({
    title: item?.title ?? '', dated: item?.dated ?? today(), text: item?.text ?? '', link: item?.link ?? '', outcome: item?.outcome ?? null,
  });
  const change = (changes: Partial<BoardValues>) => setValues(v => ({ ...v, ...changes }));

  const save = useMutation({
    mutationFn: () => {
      const mine = { ...values, link: values.link.trim(), outcome: kind === 'resolution' ? values.outcome : null };
      return item ? staffService.editBoardItem(item.id, mine) : staffService.addToBoard({ ...mine, kind });
    },
    onSuccess: async (saved) => {
      await queryClient.invalidateQueries({ queryKey: STAFF_KEY });
      toast.success(item ? `${saved.title} is up to date` : `${saved.title} is in the board room`);
      onClose();
    },
    onError: (err) => handleError(err, 'This could not be saved.'),
  });
  const missing = !values.title.trim() || !values.dated || (!values.text.trim() && !values.link.trim()) || (kind === 'resolution' && !values.outcome);
  const submit = (e: FormEvent) => { e.preventDefault(); if (!missing && !save.isPending) save.mutate(); };

  return (
    <Dialog open onOpenChange={open => { if (!open && !save.isPending) onClose(); }}>
      <DialogContent className={`sm:max-w-[600px] max-h-[90vh] overflow-y-auto border shadow-xl ${classes.content}`}>
        <form onSubmit={submit} className="space-y-4">
          <DialogHeader>
            <DialogTitle className="break-words pr-6">{item ? `Change ${item.title}` : 'Add to the board room'}</DialogTitle>
            <DialogDescription className={classes.muted}>Only the members of the board can read it.</DialogDescription>
          </DialogHeader>
          {!item && (
            <div className="space-y-2">
              <KindPicker name="board-kind" kinds={ALL_BOARD_KINDS} about={BOARD_KINDS} kind={kind} onChange={setKind} />
              <p className={`text-sm ${classes.muted}`} aria-live="polite">{BOARD_KINDS[kind].hint}</p>
            </div>
          )}
          <div className="space-y-2">
            <Label htmlFor="board-title">Title</Label>
            <Input id="board-title" value={values.title} onChange={e => change({ title: e.target.value })} maxLength={200} required autoComplete="off" />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-2 min-w-0">
              <Label htmlFor="board-dated">{BOARD_KINDS[kind].day}</Label>
              <Input id="board-dated" type="date" value={values.dated} min="2020-01-01" max="2100-12-31" onChange={e => change({ dated: e.target.value })} required />
            </div>
            {kind === 'resolution' && (
              <PickOne
                id="board-outcome" label="Outcome" none="Choose the outcome" value={values.outcome ?? ''} onChange={v => change({ outcome: (v || null) as BoardOutcome | null })}
                options={Object.entries(OUTCOMES).map(([id, o]) => ({ id, name: o.label }))}
              />
            )}
          </div>
          <div className="space-y-2">
            <Label htmlFor="board-text">Text</Label>
            <Textarea id="board-text" value={values.text} onChange={e => change({ text: e.target.value })} maxLength={10000} rows={7} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="board-link">Link to the file</Label>
            <Input id="board-link" type="url" value={values.link} onChange={e => change({ link: e.target.value })} maxLength={500} placeholder="https://" autoComplete="off" aria-describedby="board-link-hint" />
            <p id="board-link-hint" className={`text-sm ${classes.muted}`}>Write a text, give a link, or both. Share the file itself only with the board: Google Drive decides who can open it.</p>
          </div>
          <DialogFooter className="gap-2">
            <Button type="button" variant="ghost" onClick={onClose} disabled={save.isPending}>Cancel</Button>
            <Button type="submit" disabled={missing || save.isPending}>{save.isPending && <Loader2 className="animate-spin" />} {item ? 'Save' : 'Add'}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
