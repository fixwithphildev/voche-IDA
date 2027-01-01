import { useId, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { ChevronRight } from 'lucide-react';
import { cn } from '../../lib/utils';

/** As wide as the rest of the site, inside something that is as wide as the screen. */
export const FRAME = 'mx-auto w-full max-w-[1280px] px-4 md:px-8';

/** The title of a part of the front page, a line about it, and where to see all of it. */
export function BandTitle({ id, title, text, all }: { id?: string; title: string; text?: string; all?: { to: string; label: string } }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-3">
      <div className="space-y-2">
        <h2 id={id} className="text-balance text-3xl font-semibold tracking-tight md:text-4xl">{title}</h2>
        {text && <p className="max-w-2xl text-lg text-muted-foreground">{text}</p>}
      </div>
      {all && (
        <Link to={all.to} className="inline-flex min-h-11 items-center gap-1 font-medium text-primary-color hover:underline">
          {all.label}<ChevronRight size={18} aria-hidden="true" />
        </Link>
      )}
    </div>
  );
}

/** A part of the front page for visitors. className: its background, which goes from one side of the screen to the other. */
export function Band({ title, text, all, className, children }: {
  title: string; text?: string; all?: { to: string; label: string }; className?: string; children: ReactNode;
}) {
  const id = useId();
  return (
    <section aria-labelledby={id} className={cn('py-12 md:py-16', className)}>
      <div className={`${FRAME} space-y-8`}>
        <BandTitle id={id} title={title} text={text} all={all} />
        {children}
      </div>
    </section>
  );
}
