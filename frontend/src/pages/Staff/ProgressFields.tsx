import { Label } from '../../components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../../components/ui/select';
import { Textarea } from '../../components/ui/textarea';
import type { StaffTask, TaskProgress, TaskUpdate } from '../../services/staffService';
import { useDialogClasses } from '../Admin/adminUtils';
import { TASK_STATES } from './staffRoles';

const CHOICES: TaskProgress[] = ['not_started', 'in_progress', 'blocked', 'done'];

export const progressOf = (task: StaffTask): TaskUpdate => ({ status: task.status as TaskProgress, text: '' });

/** Others can only help if they know what is in the way. */
export const needsReason = (task: StaffTask, { status, text }: TaskUpdate) => status === 'blocked' && task.status !== 'blocked' && !text.trim();

/** How my task is going: a status and a note. */
export default function ProgressFields({ task, value, onChange }: { task: StaffTask; value: TaskUpdate; onChange: (value: TaskUpdate) => void }) {
  const classes = useDialogClasses();
  const id = `progress-${task.id}`;
  const blocked = value.status === 'blocked' && task.status !== 'blocked';
  return (
    <div className="grid gap-4 sm:grid-cols-[12rem_1fr]">
      <div className="space-y-2">
        <Label htmlFor={`${id}-status`}>Status</Label>
        <Select value={value.status} onValueChange={status => onChange({ ...value, status: status as TaskProgress })}>
          <SelectTrigger id={`${id}-status`} className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent className={classes.menu}>
            {CHOICES.map(s => (
              <SelectItem key={s} value={s} className={`cursor-pointer ${classes.option}`}>{TASK_STATES[s].label}</SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <div className="space-y-2">
        <Label htmlFor={`${id}-note`}>
          {blocked ? 'What is blocking it?' : <>Note <span className="font-normal text-muted-foreground">(optional)</span></>}
        </Label>
        <Textarea id={`${id}-note`} value={value.text} onChange={e => onChange({ ...value, text: e.target.value })} maxLength={1000} rows={2} />
      </div>
    </div>
  );
}
