import { Info } from 'lucide-react';
import { cn } from '../../lib/utils';

/** Stays on the trial page. Placement (sticky bar or side column) comes from className. */
export function PatientDisclaimer({ className }: { className?: string }) {
  return (
    <aside
      aria-label="Before you decide about your care"
      className={cn(
        'flex items-start gap-2 border border-[hsl(var(--border))] bg-[hsl(var(--card))]',
        className,
      )}
    >
      <Info size={18} className="mt-0.5 shrink-0 text-primary-color" aria-hidden="true" />
      <p className="font-medium">Talk to your health worker before making decisions about your care or a trial.</p>
    </aside>
  );
}
