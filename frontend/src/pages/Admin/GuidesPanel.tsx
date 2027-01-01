import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { BookOpen, ExternalLink, Pencil, Plus, Search } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Input } from '../../components/ui/input';
import { useAllGuides, useGuideToChange } from '../../hooks/useGuides';
import type { GuideRow, GuideStatus } from '../../types/blocks';
import { EmptyState, LoadingCards, ToneBadge } from './AdminParts';
import { GUIDE_STATUS, timeAgo } from './adminUtils';
import GuideForm from './GuideForm';
import { Switcher } from './WritingParts';

type Shown = 'all' | GuideStatus;
const SHOWN: { id: Shown; label: string }[] = [
  { id: 'all', label: 'All' }, { id: 'published', label: 'Published' }, { id: 'draft', label: 'Drafts' }, { id: 'archived', label: 'Hidden' },
];

/** Only for the VOCHE admins: every guide, and the form to write or change one. */
export default function GuidesPanel() {
  const [params, setParams] = useSearchParams();
  const slug = params.get('guide');
  const open = (which?: { guide: string } | { write: string }) => {
    setParams({ tab: 'guides', ...which });
    window.scrollTo({ top: 0 });
  };
  const back = () => open();

  if (params.get('write')) return <GuideForm key="new" onDone={back} />;
  if (slug) return <ChangeGuide key={slug} slug={slug} onDone={back} />;
  return <GuideList onWrite={() => open({ write: '1' })} onChange={guide => open({ guide: guide.slug })} />;
}

function ChangeGuide({ slug, onDone }: { slug: string; onDone: () => void }) {
  const { data, isLoading, error, refetch } = useGuideToChange(slug);
  const [round, setRound] = useState(0);
  if (isLoading) return <LoadingCards />;
  if (!data) {
    const missing = (error as { status?: number } | null)?.status === 404;
    return (
      <Card className="space-y-3 p-8 text-center">
        <p className="font-semibold">{missing ? 'This guide was not found. Its address may have changed.' : 'The guide could not be loaded.'}</p>
        <div className="flex flex-wrap justify-center gap-2">
          {!missing && <Button onClick={() => refetch()}>Try again</Button>}
          <Button variant="outline" onClick={onDone}>Back to the guides</Button>
        </div>
      </Card>
    );
  }
  return <GuideForm key={round} guide={data} onDone={onDone} onRestart={() => setRound(r => r + 1)} onNewest={() => refetch()} />;
}

function GuideList({ onWrite, onChange }: { onWrite: () => void; onChange: (guide: GuideRow) => void }) {
  const { data, isLoading, refetch } = useAllGuides();
  const [shown, setShown] = useState<Shown>('all');
  const [typed, setTyped] = useState('');

  if (isLoading) return <LoadingCards />;
  if (!data) {
    return (
      <div className="flex flex-wrap items-center gap-3 text-sm" role="alert">
        <p className="text-muted-foreground">The guides could not be loaded.</p>
        <Button size="sm" variant="outline" onClick={() => refetch()}>Try again</Button>
      </div>
    );
  }
  const words = typed.trim().toLowerCase();
  const list = data.filter(g => (shown === 'all' || g.status === shown)
    && (!words || [g.title, ...g.topic_names].some(text => text.toLowerCase().includes(words))));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Switcher
          label="Which guides to show" value={shown} onChange={setShown}
          options={SHOWN.map(({ id, label }) => ({ id, label: `${label} (${id === 'all' ? data.length : data.filter(g => g.status === id).length})` }))}
        />
        <Button onClick={onWrite}><Plus /> Write a guide</Button>
      </div>
      <div className="relative">
        <Search className="absolute left-3 top-3.5 h-4 w-4 text-muted-foreground" aria-hidden="true" />
        <Input type="search" aria-label="Search by title or topic" placeholder="Search by title or topic" value={typed} className="pl-10" onChange={e => setTyped(e.target.value)} />
      </div>

      {list.length === 0 ? (
        <EmptyState icon={<BookOpen size={28} />} title={data.length ? 'No guide fits' : 'No guides yet'} text={data.length ? 'Try other words, or show all guides.' : 'Write the first one. You can save it as a draft.'} />
      ) : (
        <Card className="p-0">
          <ul className="divide-y divide-border">
            {list.map(guide => (
              <li key={guide.id} className="flex flex-wrap items-center gap-x-6 gap-y-3 p-4">
                <div className="min-w-[min(240px,100%)] flex-1 space-y-1">
                  <h3 className="break-words font-medium">{guide.title}</h3>
                  <p className="break-words text-xs text-muted-foreground">
                    {[
                      guide.topic_names.length ? guide.topic_names.join(', ') : 'No topic',
                      guide.is_universal_trial_guide && 'Shown with every trial',
                      guide.reviewer_names.length ? `Reviewed by ${guide.reviewer_names.join(', ')}` : 'No reviewer',
                      `Changed ${timeAgo(guide.updated_at)}`,
                    ].filter(Boolean).join(' · ')}
                  </p>
                </div>
                <ToneBadge tone={GUIDE_STATUS[guide.status].tone}>{GUIDE_STATUS[guide.status].label}</ToneBadge>
                <div className="flex gap-2">
                  <Button size="sm" variant="outline" aria-label={`Change ${guide.title}`} onClick={() => onChange(guide)}><Pencil /> Change</Button>
                  <Button asChild size="sm" variant="ghost"><Link to={`/guides/${guide.slug}`} aria-label={`Open the page of ${guide.title}`}><ExternalLink /> Open</Link></Button>
                </div>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}
