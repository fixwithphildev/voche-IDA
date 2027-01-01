import { Link } from 'react-router-dom';
import { BookOpen, Calendar, MessagesSquare, Signpost } from 'lucide-react';
import { Button } from '../ui/button';
import { FRAME } from './Band';
import { OneDoorPicture } from './OneDoorPicture';
import { StartPanel, type StartLink } from './StartPanel';

const OPEN: StartLink[] = [
  { to: '/events', title: 'Events', text: 'Webinars and conferences', icon: Calendar, colour: 'trust-teal' },
  { to: '/guides', title: 'Guides', text: 'Clinical trials in plain words', icon: Signpost, colour: 'trust-blue' },
  { to: '/resources', title: 'Resources', text: 'Toolkits, reports and videos', icon: BookOpen, colour: 'trust-purple' },
  { to: '/community', title: 'Discussions', text: 'In the open communities', icon: MessagesSquare, colour: 'trust-coral' },
];

/** What VOCHE is, and what someone can do at once, without an account. */
export function Opening() {
  return (
    <>
      <div className="overflow-hidden bg-brand-ink text-white">
        <div className={`${FRAME} grid grid-cols-1 items-center gap-10 pb-32 pt-10 md:pb-40 md:pt-16 lg:grid-cols-[minmax(0,1fr)_27rem] xl:grid-cols-[minmax(0,1fr)_31rem]`}>
          <div className="space-y-6">
            <h1 className="text-balance text-[2.5rem] font-semibold leading-[1.08] tracking-tight md:text-6xl">
              <span className="text-brand-aqua">One door</span> to every health community
            </h1>
            <p className="max-w-xl text-lg leading-relaxed text-white/90 md:text-xl md:leading-relaxed">
              VOCHE is a neutral place where patients, caregivers, health workers, researchers and civil society meet, learn and act together for health equity.
            </p>
            <div className="flex flex-wrap gap-3">
              <Button asChild variant="hero" size="lg" className="text-base"><Link to="/signup">Create an account</Link></Button>
              <Button asChild variant="outline" size="lg" className="border-white/40 bg-transparent text-base text-white hover:bg-white/10 hover:text-white"><Link to="/sign-in">Sign in</Link></Button>
            </div>
            <p className="text-sm text-white/80">
              Voices of Community for Health Equity. Hosted by the{' '}
              <a href="https://www.id-alliance.org/" target="_blank" rel="noreferrer" className="underline underline-offset-2">Infectious Disease Alliance</a>.
            </p>
          </div>
          <OneDoorPicture className="mx-auto w-full max-w-sm lg:max-w-none" />
        </div>
      </div>
      <StartPanel title="Look around first" text="You need no account for this." links={OPEN} />
    </>
  );
}
