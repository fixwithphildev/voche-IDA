import Navigation from './Navigation';
import Footer from './Footer.tsx'
import ConductDialog from './ConductDialog';
import SkipLink from './SkipLink';
import { Navigate, Outlet, useLocation } from "react-router-dom";
import FeedbackModal from './FeedbackModal';
import { useAuth } from '../contexts/AuthContext';
import { useLiveNotifications } from '../hooks/useNotifications';
import { MAIN_ID } from '../utils/pageTitle';

// Someone still finishing sign-up can read what they are agreeing to
const OPEN_DURING_ONBOARDING = ['/privacy', '/terms', '/code-of-conduct'];

export default function Layout() {
  const { user } = useAuth();
  const { pathname } = useLocation();
  useLiveNotifications();

  // The staff area has its own login, so a VOCHE account that isn't finished doesn't matter there
  const isStaffPage = /^\/staff(\/|$)/.test(pathname);
  if (user && (!user.user_type || user.user_type_needs_review) && !isStaffPage && !OPEN_DURING_ONBOARDING.includes(pathname)) {
    return <Navigate to="/onboarding" replace />;
  }

  return (
    <div className="min-h-screen bg-background">
      <SkipLink />
      <Navigation />
      <main id={MAIN_ID} tabIndex={-1} className={pathname === '/' ? 'outline-none' : 'app-container outline-none'}>
        <Outlet/>
      </main>
      <Footer />
      <FeedbackModal />
      <ConductDialog quiet={isStaffPage || OPEN_DURING_ONBOARDING.includes(pathname)} />
    </div>
  );
}
