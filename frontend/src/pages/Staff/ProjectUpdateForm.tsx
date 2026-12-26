import { useState, type FormEvent } from 'react';
import { useMutation } from '@tanstack/react-query';
import { toast } from 'sonner';
import { Loader2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Label } from '../../components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../../components/ui/select';
import { Textarea } from '../../components/ui/textarea';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type Project, type ProjectStage } from '../../services/staffService';
import { useDialogClasses } from '../Admin/adminUtils';
import KindPicker from './KindPicker';
import { ALL_HEALTH, ALL_PROJECT_STAGES, HEALTH, isOver, PROJECT_STAGES } from './projectStates';

/** How the project is going now. The rules are checked by the server too (staff_project_service.py). */
export default function ProjectUpdateForm({ project: p, onSaved, onCancel }: { project: Project; onSaved: (project: Project) => void; onCancel?: () => void }) {
  const classes = useDialogClasses();
  const { handleError } = useErrorHandler();
  const [stage, setStage] = useState(p.stage);
  const [health, setHealth] = useState(p.health);
  const [text, setText] = useState('');
  const save = useMutation({
    mutationFn: () => staffService.updateProject(p.id, { stage, health, text }),
    onSuccess: result => { toast.success('The update is saved'); onSaved(result); },
    onError: (err) => handleError(err, 'The update could not be saved.'),
  });
  const over = isOver(stage);
  const [wrong, why] = [!over && health !== 'green', (stage === 'on_hold' || stage === 'stopped') && stage !== p.stage];
  const same = stage === p.stage && health === p.health;
  const stillOpen = p.tasks - p.tasks_done;
  const missing = (wrong || why) && !text.trim();
  const submit = (e: FormEvent) => { e.preventDefault(); if (!missing && !save.isPending) save.mutate(); };
  return (
    <Card className="p-5">
      <form onSubmit={submit} className="space-y-4">
        <h3 className="font-semibold">How is it going?</h3>
        <div className="grid gap-4 sm:grid-cols-[13rem_minmax(0,1fr)]">
          <div className="space-y-2">
            <Label htmlFor="update-stage">How far it is</Label>
            <Select value={stage} onValueChange={s => { if (s) setStage(s as ProjectStage); }}>
              <SelectTrigger id="update-stage" className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent className={classes.menu}>
                {ALL_PROJECT_STAGES.map(s => <SelectItem key={s} value={s} className={`cursor-pointer ${classes.option}`}>{PROJECT_STAGES[s].label}</SelectItem>)}
              </SelectContent>
            </Select>
          </div>
          {!over && <KindPicker name="update-health" legend="Does it go well?" kinds={ALL_HEALTH} about={HEALTH} kind={health} onChange={setHealth} />}
        </div>
        {over && stillOpen > 0 && (
          <p className="text-sm">{stillOpen === 1 ? '1 task is still open. It stays with the person who does it.' : `${stillOpen} tasks are still open. They stay with the people who do them.`}</p>
        )}
        <div className="space-y-2">
          <Label htmlFor="update-text">{why ? 'Why' : wrong ? 'What is wrong, and what would help' : 'What is new'}</Label>
          <Textarea id="update-text" value={text} onChange={e => setText(e.target.value)} maxLength={2000} rows={3} required={wrong || why} aria-describedby="update-text-hint" />
          <p id="update-text-hint" className="text-sm text-muted-foreground">
            Everyone who sees the project can read it.{same && !wrong && ' Without news you can save it empty, so that others know nothing has changed.'}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button type="submit" disabled={missing || save.isPending}>{save.isPending && <Loader2 className="animate-spin" />} Save the update</Button>
          {onCancel && <Button type="button" variant="ghost" onClick={onCancel} disabled={save.isPending}>Cancel</Button>}
        </div>
      </form>
    </Card>
  );
}
