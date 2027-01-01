import { useId, useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Search, type LucideIcon } from 'lucide-react';
import { useTopics } from '../../hooks/useTopics';
import { useTrialOverview } from '../../hooks/useTrials';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { FRAME } from './Band';

/** colour: a pair from index.css, such as trust-teal */
export interface StartLink { to: string; title: string; text: string; icon: LucideIcon; colour: string }

/** Half on the dark opening and half on the page: a search for trials, and four places to go. */
export function StartPanel({ title, text, links }: { title: string; text: string; links: StartLink[] }) {
  const id = useId();
  const navigate = useNavigate();
  const [words, setWords] = useState('');
  const { data: overview } = useTrialOverview();
  const { data: topics = [] } = useTopics({ featured: true });

  const search = (e: FormEvent) => {
    e.preventDefault();
    navigate(words.trim() ? `/trials?${new URLSearchParams({ search: words.trim() })}` : '/trials');
  };

  return (
    <section aria-labelledby={id} className={`${FRAME} relative z-10 -mt-20 md:-mt-24`}>
      <div className="grid grid-cols-1 gap-8 rounded-2xl border border-border bg-card p-5 shadow-lg md:p-8 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] lg:gap-12">
        <div className="space-y-5">
          <div className="space-y-1">
            <h2 id={id} className="text-2xl font-semibold tracking-tight">{title}</h2>
            <p className="text-muted-foreground">{text}</p>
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
          {links.map(({ to, title, text, icon: Icon, colour }) => (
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
