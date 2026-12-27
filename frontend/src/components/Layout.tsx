import Navigation from './Navigation';
import Footer from './Footer.tsx'
import ConductDialog from './ConductDialog';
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
      {/* For people who use the keyboard: past the menu in one step. It only shows when they reach it */}
      <a
        href={`#${MAIN_ID}`}
        onClick={e => {
          e.preventDefault();
          document.getElementById(MAIN_ID)?.focus();
        }}
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded-lg focus:bg-card focus:px-4 focus:py-3 focus:text-sm focus:font-semibold focus:text-primary focus:shadow-lg"
      >
        Skip to content
      </a>
      <Navigation />
      <main id={MAIN_ID} tabIndex={-1} className="app-container outline-none">
        <Outlet/>
      </main>
      <Footer />
      <FeedbackModal />
      <ConductDialog quiet={isStaffPage || OPEN_DURING_ONBOARDING.includes(pathname)} />
    </div>
  );
}
