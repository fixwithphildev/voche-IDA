export interface View<Id extends string> { id: Id; label: string; waiting?: number }

/** The parts of one tab, next to each other. */
export default function ViewSwitch<Id extends string>({ views, view, label, onChange }: {
  views: View<Id>[]; view: Id; label: string; onChange: (id: Id) => void;
}) {
  if (views.length < 2) return null;
  return (
    <div className="flex flex-wrap gap-1 rounded-xl border border-[hsl(var(--border))] p-1" role="group" aria-label={label}>
      {views.map(v => (
        <button
          key={v.id} type="button" aria-pressed={view === v.id} onClick={() => onChange(v.id)}
          className={`rounded-lg px-3 py-1.5 min-h-10 md:min-h-0 text-sm font-medium cursor-pointer transition-colors ${
            view === v.id ? 'bg-primary-color/10 text-primary-color' : 'text-muted-foreground hover:text-foreground'}`}
        >
          {v.label}{!!v.waiting && <span aria-label={`, ${v.waiting} waiting for you`}> ({v.waiting})</span>}
        </button>
      ))}
    </div>
  );
}
