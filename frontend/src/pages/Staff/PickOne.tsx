import { Label } from '../../components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../../components/ui/select';
import { useDialogClasses } from '../Admin/adminUtils';

const NONE = 'none'; // the select doesn't accept an empty value

/** A labelled list where nothing may be chosen: '' stands for the `none` choice. */
export default function PickOne({ id, label, none, value, onChange, options, hint }: {
  id: string; label: string; none: string; value: string; onChange: (value: string) => void;
  options: { id: string; name: string }[]; hint?: string;
}) {
  const classes = useDialogClasses();
  // When the options arrive after the value, the select reports an empty value by itself. Nobody chose that.
  const change = (chosen: string) => { if (chosen) onChange(chosen === NONE ? '' : chosen); };
  return (
    <div className="space-y-2">
      <Label htmlFor={id}>{label}</Label>
      <Select value={options.some(o => o.id === value) ? value : NONE} onValueChange={change}>
        <SelectTrigger id={id} className="w-full" aria-describedby={hint ? `${id}-hint` : undefined}><SelectValue /></SelectTrigger>
        <SelectContent className={classes.menu}>
          <SelectItem value={NONE} className={`cursor-pointer ${classes.option}`}>{none}</SelectItem>
          {options.map(o => (
            <SelectItem key={o.id} value={o.id} className={`cursor-pointer ${classes.option}`}>{o.name}</SelectItem>
          ))}
        </SelectContent>
      </Select>
      {hint && <p id={`${id}-hint`} className={`text-sm ${classes.muted}`}>{hint}</p>}
    </div>
  );
}
