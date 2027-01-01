import { Outlet } from 'react-router-dom';
import { MAIN_ID } from '../utils/pageTitle';
import Navigation from './Navigation';
import SkipLink from './SkipLink';

/** Login, sign-up and password pages: with the bar of the site, so that people can always go back, and without its footer. */
export default function AuthLayout({ menu = true }: {
  /** False while someone finishes a new account: first the questions, then the site. */
  menu?: boolean;
}) {
  return (
    <div className="flex min-h-screen flex-col bg-background">
      {menu && <><SkipLink /><Navigation /></>}
      <main id={MAIN_ID} tabIndex={-1} className="flex flex-1 flex-col outline-none">
        <Outlet />
      </main>
    </div>
  );
}
