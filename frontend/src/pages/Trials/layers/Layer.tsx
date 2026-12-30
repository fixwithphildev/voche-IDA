import type { ReactNode } from 'react';
import type { LucideIcon } from 'lucide-react';
import { Button } from '../../../components/ui/button';
import { Card } from '../../../components/ui/card';

/** One of the five layers of a trial page: a heading and what sits under it. */
export function Layer({ id, title, icon: Icon, children }: {
  id: string;
  title: string;
  icon: LucideIcon;
  children: ReactNode;
}) {
  return (
    <section id={id} className="space-y-4 scroll-mt-24" aria-labelledby={`${id}-title`}>
      <h2 id={`${id}-title`} className="text-2xl font-bold flex items-center gap-2">
        <Icon className="text-accent-foreground shrink-0" aria-hidden="true" /> {title}
      </h2>
      {children}
    </section>
  );
}

export const PANEL = 'border border-[hsl(var(--border))] bg-[hsl(var(--card))]';

/** Nothing to show yet: say so and offer a next step. */
export function EmptyPanel({ children }: { children: ReactNode }) {
  return <Card className={`p-6 text-sm border-dashed ${PANEL}`}>{children}</Card>;
}

export function LoadFailed({ what, onRetry }: { what: string; onRetry: () => void }) {
  return (
    <EmptyPanel>
      <p className="text-muted-foreground mb-3">Could not load {what}.</p>
      <Button variant="outline" size="sm" className="border-[hsl(var(--border))]" onClick={onRetry}>Retry</Button>
    </EmptyPanel>
  );
}
