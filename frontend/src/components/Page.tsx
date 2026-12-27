import { Suspense, useEffect, useLayoutEffect, type ReactNode } from 'react';
import { useLocation, useNavigationType } from 'react-router-dom';
import { PageProblem } from './PageProblem';
import { Spinner } from './ui/spinner';
import { MAIN_ID, setPageTitle } from '../utils/pageTitle';

/**
 * Around every page of App.tsx. The page's own file is only fetched when someone opens it, which keeps
 * the first visit light. A screen reader hears the new title, and starts at the top of the new page.
 */
export default function Page({ title, children }: { title: string; children: ReactNode }) {
  const { pathname } = useLocation();
  const how = useNavigationType();

  // Before the page's own effects: a page that knows better (the name of a trial) sets its title after this
  useLayoutEffect(() => setPageTitle(title), [title, pathname]);

  useEffect(() => {
    if (how === 'POP') return; // the first page, or back and forward: the browser knows where they were
    window.scrollTo(0, 0);
    const main = document.getElementById(MAIN_ID);
    if (main && !main.contains(document.activeElement)) main.focus({ preventScroll: true });
    // only when another page opens, not when the same page changes what is after the ? in its address
  }, [pathname]); // eslint-disable-line react-hooks/exhaustive-deps

  // With a key, the circle shows at once on slow internet. Without it the old page would just stay
  return (
    <PageProblem path={pathname}>
      <Suspense
        key={title}
        fallback={
          <div className="min-h-[80vh] flex items-center justify-center">
            <Spinner size="lg" />
          </div>
        }
      >
        {children}
      </Suspense>
    </PageProblem>
  );
}
