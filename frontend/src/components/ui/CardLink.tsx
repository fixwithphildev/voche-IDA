import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import type { BackTo } from '../../hooks/useBackTo';

/**
 * The title of a card that opens a page. The whole card can be clicked with a mouse;
 * this is the link in it for the keyboard and for screen readers.
 * back: the list it is in, when the page it opens belongs somewhere else.
 */
export function CardLink({ to, back, children }: { to: string; back?: BackTo; children: ReactNode }) {
  // Without stopPropagation the card would open the same page a second time
  return <Link to={to} state={back && { back }} onClick={e => e.stopPropagation()} className="rounded-sm">{children}</Link>;
}
