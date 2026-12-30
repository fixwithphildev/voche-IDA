/** Days are text, as YYYY-MM-DD: they are the same everywhere, and they sort by themselves. */
export const dayOf = (date: Date) => date.toLocaleDateString('en-CA');
export const dateOf = (day: string) => new Date(`${day}T00:00`);
/** Where the visitor is. */
export const today = () => dayOf(new Date());

export function addDays(day: string, count: number): string {
  const [year, month, date] = day.split('-').map(Number);
  return dayOf(new Date(year, month - 1, date + count));
}
export const daysBetween = (from: string, to: string) => Math.round((dateOf(to).getTime() - dateOf(from).getTime()) / 86_400_000);
/** The first day of the month that many months later. */
export function addMonths(month: string, count: number): string {
  const [year, number] = month.split('-').map(Number);
  return dayOf(new Date(year, number - 1 + count, 1));
}

/** The weeks of a month, from Monday to Sunday. */
export function monthDays(month: string): string[] {
  const first = `${month.slice(0, 7)}-01`;
  const before = (dateOf(first).getDay() + 6) % 7;
  const length = dateOf(addDays(addMonths(first, 1), -1)).getDate();
  return Array.from({ length: Math.ceil((before + length) / 7) * 7 }, (_, i) => addDays(first, i - before));
}

export const monthName = (day: string) => dateOf(day).toLocaleDateString('en-GB', { month: 'long', year: 'numeric' });
export const longDay = (day: string) => dateOf(day).toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' });
export const shortDay = (day: string) => dateOf(day).toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' });
export const clock = (moment: string) => new Date(moment).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
export const myTimeZone = () => Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
