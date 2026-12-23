import { cn } from '../../lib/utils';

/** The ring of the VOCHE logo as a quiet decoration on dark panels: coral, aqua and lilac, in the logo's order. */
export function BrandArcs({ className }: { className?: string }) {
  const arc = { fill: 'none', strokeWidth: 26, pathLength: 360, strokeDasharray: '106 254', cx: 100, cy: 100, r: 80 };
  return (
    <svg viewBox="0 0 200 200" aria-hidden="true" className={cn('pointer-events-none absolute', className)}>
      <circle {...arc} className="stroke-brand-coral" transform="rotate(-83 100 100)" />
      <circle {...arc} className="stroke-brand-aqua" transform="rotate(37 100 100)" />
      <circle {...arc} className="stroke-brand-lilac" transform="rotate(157 100 100)" />
    </svg>
  );
}
