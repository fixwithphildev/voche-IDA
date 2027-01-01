import { lazy, type ComponentType } from 'react';
import { Routes, Route } from "react-router-dom";
import './App.css'

import Layout from "./components/Layout";
import AuthLayout from "./components/AuthLayout";
import Page from './components/Page';
import Home from './pages/Home';
import ProfileRedirect from "./pages/ProfileRedirect";

// Each of these is a file of its own, fetched when someone opens the page
const Trials = lazy(() => import('./pages/Trials/Trials'));
const TrialDetail = lazy(() => import('./pages/Trials/TrialDetail'));
const Topics = lazy(() => import('./pages/Topics/Topics'));
const TopicPage = lazy(() => import('./pages/Topics/TopicPage'));
const Guides = lazy(() => import('./pages/Guides/Guides'));
const GuidePage = lazy(() => import('./pages/Guides/GuidePage'));
const Requests = lazy(() => import('./pages/Requests/Requests'));
const RequestDetail = lazy(() => import('./pages/Requests/RequestDetail'));
const RequestForm = lazy(() => import('./pages/Requests/RequestForm'));
const Messages = lazy(() => import('./pages/Messages/Messages'));
const Community = lazy(() => import('./pages/Community/Community'));
const PostDetails = lazy(() => import('./pages/Community/PostDetails'));
const CommunitySpace = lazy(() => import('./pages/Community/CommunitySpace'));
const AskForCommunity = lazy(() => import('./pages/Community/AskForCommunity'));
const News = lazy(() => import('./pages/News'));
const Directory = lazy(() => import('./pages/Directory/Directory'));
const MyDirectoryProfile = lazy(() => import('./pages/Directory/MyProfile'));
const Resources = lazy(() => import('./pages/Resources/Resources'));
const ResourceDetails = lazy(() => import('./pages/Resources/ResourceDetails'));
const Events = lazy(() => import('./pages/Events/Events'));
const EventDetails = lazy(() => import('./pages/Events/EventDetails'));
const MyCalendar = lazy(() => import('./pages/Calendar/MyCalendar'));
const Assistant = lazy(() => import('./pages/Assistant'));
const PatientDashboard = lazy(() => import('./pages/PatientDashboard/PatientDashboard'));
const HCPDashboard = lazy(() => import('./pages/HCPDashboard/HCPDashboard'));
const Notifications = lazy(() => import('./pages/Notifications'));
const AdminDashboard = lazy(() => import('./pages/Admin/AdminDashboard'));
const StaffArea = lazy(() => import('./pages/Staff/StaffArea'));
const StaffLogin = lazy(() => import('./pages/Staff/StaffLogin'));
const SignInChoice = lazy(() => import('./pages/Auth/SignInChoice'));
const Surveys = lazy(() => import('./pages/Surveys/Surveys'));
const SurveyRunner = lazy(() => import('./pages/Surveys/SurveyRunner'));
const SurveyBuilder = lazy(() => import('./pages/Surveys/SurveyBuilder'));
const Login = lazy(() => import('./pages/Auth/Login'));
const Signup = lazy(() => import('./pages/Auth/Signup'));
const ForgotPassword = lazy(() => import('./pages/Auth/ForgotPassword'));
const ResetPassword = lazy(() => import('./pages/Auth/ResetPassword'));
const Onboarding = lazy(() => import('./pages/Auth/Onboarding'));
const CodeOfConduct = lazy(() => import('./pages/Legal/CodeOfConduct'));
const Privacy = lazy(() => import('./pages/Legal/Privacy'));
const Terms = lazy(() => import('./pages/Legal/Terms'));
const NotFound = lazy(() => import('./pages/Error/NotFound'));
const Forbidden = lazy(() => import('./pages/Error/Forbidden'));

/** The title is what the browser tab says. Pages about one thing change it to its name (usePageTitle). */
const page = (title: string, Content: ComponentType) => <Page title={title}><Content /></Page>;

export default function App() {
  return (
    <Routes>
      {/* Auth Routes */}
      <Route element={<AuthLayout />}>
        <Route path="/login" element={page('Public login', Login)} />
        <Route path="/signup" element={page('Create an account', Signup)} />
        <Route path="/forgot-password" element={page('Forgot your password', ForgotPassword)} />
        <Route path="/reset-password" element={page('Choose a new password', ResetPassword)} />
      </Route>
      <Route element={<AuthLayout menu={false} />}>
        <Route path="/onboarding" element={page('Finish your account', Onboarding)} />
        <Route path="/profile" element={<ProfileRedirect />} />
      </Route>

      {/* Protected / App Routes */}
      <Route element={<Layout />}>
        <Route path="/" element={page('', Home)} />
        <Route path="/trials" element={page('Clinical trials', Trials)} />
        <Route path="/trials/:id" element={page('Clinical trial', TrialDetail)} />
        <Route path="/topics" element={page('Topics', Topics)} />
        <Route path="/topics/:slug" element={page('Topic', TopicPage)} />
        <Route path="/guides" element={page('Guides', Guides)} />
        <Route path="/guides/:slug" element={page('Guide', GuidePage)} />
        <Route path="/requests" element={page('Requests', Requests)} />
        <Route path="/requests/new" element={page('New Request', RequestForm)} />
        <Route path="/requests/:id" element={page('Request', RequestDetail)} />
        <Route path="/requests/:id/edit" element={page('Edit your Request', RequestForm)} />
        <Route path="/community" element={page('Communities', Community)} />
        <Route path="/communities/apply" element={page('Ask for a community', AskForCommunity)} />
        <Route path="/community/:slug" element={page('Community', CommunitySpace)} />
        <Route path="/community/:communityId/posts/:postId" element={page('Discussion', PostDetails)} />
        <Route path="/news" element={page('News', News)} />
        <Route path="/directory" element={page('People directory', Directory)} />
        <Route path="/directory/me" element={page('My profile in the directory', MyDirectoryProfile)} />
        <Route path="/resources" element={page('Resources', Resources)} />
        <Route path="/resources/:id" element={page('Resource', ResourceDetails)} />
        <Route path="/events" element={page('Events', Events)} />
        <Route path="/events/:id" element={page('Event', EventDetails)} />
        <Route path="/calendar" element={page('My calendar', MyCalendar)} />
        <Route path="/assistant" element={page('VOCHE Assistant', Assistant)} />
        <Route path="/patientdashboard" element={page('My dashboard', PatientDashboard)} />
        <Route path="/hcpdashboard" element={page('My dashboard', HCPDashboard)} />
        <Route path="/notifications" element={page('Notifications', Notifications)} />
        <Route path="/messages" element={page('Messages', Messages)} />
        <Route path="/admin" element={page('Admin portal', AdminDashboard)} />
        <Route path="/sign-in" element={page('Sign in', SignInChoice)} />
        <Route path="/staff" element={page('Staff area', StaffArea)} />
        <Route path="/staff/login" element={page('Staff login', StaffLogin)} />
        <Route path="/surveys" element={page('Surveys', Surveys)} />
        <Route path="/surveys/manage" element={page('Manage surveys', SurveyBuilder)} />
        <Route path="/surveys/:id/take" element={page('Survey', SurveyRunner)} />
        <Route path="/privacy" element={page('Privacy Policy', Privacy)} />
        <Route path="/terms" element={page('Terms of Service', Terms)} />
        <Route path="/code-of-conduct" element={page('Code of Conduct', CodeOfConduct)} />
        <Route path="/403" element={page('No access', Forbidden)} />
        <Route path="/404" element={page('Page not found', NotFound)} />
        {/* Any other address */}
        <Route path="*" element={page('Page not found', NotFound)} />
      </Route>
    </Routes>
  );
}
