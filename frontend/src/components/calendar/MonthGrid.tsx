import type { LucideIcon } from 'lucide-react';
import { longDay, monthDays, today } from '../../utils/days';
import { Card } from '../ui/card';

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const FIT = 3; // in one day of the month

/** Something on one day. tone: a trust- colour. short: instead of its title, in the small space of a day. */
export interface DayItem { key: string; title: string; short?: string; tone: string; icon: LucideIcon }

/** The weeks of a month. Each day is a button; what is on it is listed next to the month. */
export function MonthGrid({ month, chosen, onChoose, itemsOn }: {
  /** YYYY-MM */
  month: string; chosen: string; onChoose: (day: string) => void; itemsOn: (day: string) => DayItem[];
}) {
  return (
    <Card className="overflow-hidden p-0">
      <div className="grid grid-cols-7 border-b border-[hsl(var(--border))]" aria-hidden>
        {WEEKDAYS.map(name => <span key={name} className="py-2 text-center text-xs font-semibold text-muted-foreground">{name}</span>)}
      </div>
      <div className="grid grid-cols-7 gap-px bg-[hsl(var(--border))]">
        {monthDays(month).map(day => (
          <MonthDay key={day} day={day} items={itemsOn(day)} outside={!day.startsWith(month)} chosen={day === chosen} onChoose={() => onChoose(day)} />
        ))}
      </div>
    </Card>
  );
}

function MonthDay({ day, items, outside, chosen, onChoose }: { day: string; items: DayItem[]; outside: boolean; chosen: boolean; onChoose: () => void }) {
  const isToday = day === today();
  const fits = items.length > FIT ? items.slice(0, FIT - 1) : items;
  return (
    <button
      type="button" onClick={onChoose} aria-pressed={chosen} aria-current={isToday ? 'date' : undefined}
      aria-label={`${longDay(day)}${items.length ? `: ${items.map(item => item.title).join(', ')}` : ''}`}
      className={`relative min-w-0 min-h-14 md:min-h-28 p-1 flex flex-col gap-1 text-left cursor-pointer bg-card hover:bg-muted focus-visible:z-10 ${
        chosen ? 'z-[1] ring-2 ring-inset ring-primary-color' : ''}`}
    >
      <span className={`self-center md:self-start min-w-7 h-7 px-1 rounded-full text-sm flex items-center justify-center ${
        isToday ? 'bg-primary-color text-primary-foreground font-semibold' : outside ? 'text-muted-foreground' : 'font-medium'}`}
      >
        {Number(day.slice(8))}
      </span>
      {/* On a phone there is only room for a dot each */}
      <span className="flex md:hidden justify-center gap-0.5 flex-wrap">
        {items.slice(0, 4).map(item => <span key={item.key} className={`w-2 h-2 rounded-full ${item.tone} bg-current`} />)}
      </span>
      {fits.map(({ key, title, short, tone, icon: Icon }) => (
        <span key={key} className={`hidden md:flex gap-1 rounded px-1.5 py-0.5 text-xs font-medium min-w-0 ${tone}`}>
          <Icon size={12} className="hidden xl:block shrink-0 mt-0.5" aria-hidden />
          <span className="line-clamp-2 break-words min-w-0">{short ?? title}</span>
        </span>
      ))}
      {items.length > fits.length && <span className="hidden md:block px-1.5 text-xs text-muted-foreground">+{items.length - fits.length} more</span>}
    </button>
  );
}
