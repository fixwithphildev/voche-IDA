import type { LucideIcon } from 'lucide-react';

/** What it is: one choice, with all of them on the screen. */
export default function KindPicker<Kind extends string>({ name, legend = 'What', kinds, about, kind, onChange }: {
  name: string; legend?: string; kinds: Kind[]; about: Record<Kind, { label: string; icon: LucideIcon }>; kind: Kind; onChange: (kind: Kind) => void;
}) {
  return (
    <fieldset>
      <legend className="text-sm font-medium mb-2">{legend}</legend>
      <div className="flex flex-wrap gap-2">
        {kinds.map(k => {
          const { icon: Icon, label } = about[k];
          return (
            <label
              key={k}
              className={`flex items-center gap-1.5 rounded-full border px-3 py-1.5 min-h-10 md:min-h-0 text-sm font-medium cursor-pointer has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring ${
                kind === k ? 'bg-primary-color text-primary-foreground border-primary-color' : 'border-[hsl(var(--border))]'}`}
            >
              <input type="radio" name={name} value={k} checked={kind === k} onChange={() => onChange(k)} className="sr-only" />
              <Icon size={14} aria-hidden /> {label}
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}
