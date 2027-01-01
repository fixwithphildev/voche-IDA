import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { BookOpen, Calendar, MessagesSquare, Search, Signpost, type LucideIcon } from 'lucide-react';
import { useTopics } from '../../hooks/useTopics';
import { useTrialOverview } from '../../hooks/useTrials';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { FRAME } from './Band';
import { OneDoorPicture } from './OneDoorPicture';

const OPEN: { to: string; title: string; text: string; icon: LucideIcon; colour: string }[] = [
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
      <LookAround />
    </>
  );
}

/** Half on the dark opening and half on the page: a search for trials, and the other pages that are open to everyone. */
function LookAround() {
  const navigate = useNavigate();
  const [words, setWords] = useState('');
  const { data: overview } = useTrialOverview();
  const { data: topics = [] } = useTopics({ featured: true });

  const search = (e: FormEvent) => {
    e.preventDefault();
    navigate(words.trim() ? `/trials?${new URLSearchParams({ search: words.trim() })}` : '/trials');
  };

  return (
    <section aria-labelledby="look-around" className={`${FRAME} relative z-10 -mt-20 md:-mt-24`}>
      <div className="grid grid-cols-1 gap-8 rounded-2xl border border-border bg-card p-5 shadow-lg md:p-8 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] lg:gap-12">
        <div className="space-y-5">
          <div className="space-y-1">
            <h2 id="look-around" className="text-2xl font-semibold tracking-tight">Look around first</h2>
            <p className="text-muted-foreground">You need no account for this.</p>
          </div>
          <form role="search" onSubmit={search} className="space-y-2">
            <label htmlFor="trial-search" className="block font-medium">
              {overview?.trials ? `Search ${overview.trials.toLocaleString()} clinical trials in ${overview.countries.toLocaleString()} countries` : 'Search for a clinical trial'}
            </label>
            <div className="flex flex-col gap-2 sm:flex-row">
              <div className="relative flex-1">
                <Search size={18} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
                <Input id="trial-search" type="search" maxLength={100} value={words} onChange={e => setWords(e.target.value)} placeholder="For example: malaria Kenya" className="h-12 pl-10 md:text-base" />
              </div>
              <Button type="submit" className="h-12 px-6 text-base">Search</Button>
            </div>
          </form>
          {topics.length > 0 && (
            <div className="flex flex-wrap items-center gap-2">
              <span className="mr-1 text-sm text-muted-foreground">Or start with a topic:</span>
              {topics.slice(0, 4).map(topic => (
                <Link key={topic.id} to={`/topics/${topic.slug}`} className="inline-flex min-h-11 items-center rounded-full border border-input px-4 text-sm font-medium hover:border-primary-color hover:bg-primary-muted hover:text-primary-color md:min-h-9">
                  {topic.name}
                </Link>
              ))}
            </div>
          )}
        </div>

        <ul className="grid grid-cols-1 content-center gap-2 sm:grid-cols-2 lg:border-l lg:border-border lg:pl-12">
          {OPEN.map(({ to, title, text, icon: Icon, colour }) => (
            <li key={to}>
              <Link to={to} className="group flex h-full items-center gap-3 rounded-xl p-2 hover:bg-muted lg:flex-col lg:items-start lg:p-3">
                <span className={`${colour} flex h-11 w-11 shrink-0 items-center justify-center rounded-xl`}><Icon size={22} aria-hidden="true" /></span>
                <span>
                  <span className="block font-semibold group-hover:text-primary-color">{title}</span>
                  <span className="block text-sm text-muted-foreground">{text}</span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
