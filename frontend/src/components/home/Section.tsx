import { useId, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { ChevronRight } from 'lucide-react';

/** A part of the home page: its title, a line about it, and where to see all of it. */
export function Section({ title, text, all, children }: { title: string; text?: string; all?: { to: string; label: string }; children: ReactNode }) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
        <div className="space-y-1">
          <h2 id={id} className="text-2xl font-semibold tracking-tight">{title}</h2>
          {text && <p className="max-w-2xl text-muted-foreground">{text}</p>}
        </div>
        {all && (
          <Link to={all.to} className="inline-flex min-h-11 items-center gap-1 text-sm font-medium text-primary-color hover:underline md:min-h-0">
            {all.label}<ChevronRight size={16} aria-hidden="true" />
          </Link>
        )}
      </div>
      {children}
    </section>
  );
}
