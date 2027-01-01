/** A day like a leaf of a calendar. small: in a list on the side. */
export function DayLeaf({ day, small }: { day: Date; small?: boolean }) {
  return (
    <span className={`shrink-0 self-start overflow-hidden rounded-xl border border-border bg-card text-center ${small ? 'w-14' : 'w-[4.5rem] sm:w-20'}`}>
      <span className={`block bg-brand-coral font-semibold text-brand-ink ${small ? 'py-0.5 text-xs' : 'py-1 text-sm'}`}>{day.toLocaleDateString(undefined, { month: 'short' })}</span>
      <span className={`block font-semibold leading-none ${small ? 'pt-1.5 text-xl' : 'pt-1.5 text-3xl'}`}>{day.getDate()}</span>
      <span className="block pb-1.5 pt-1 text-xs text-muted-foreground">{day.toLocaleDateString(undefined, { weekday: 'short' })}</span>
    </span>
  );
}
