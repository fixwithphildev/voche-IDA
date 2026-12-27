import { useSearchParams } from 'react-router-dom';
import ApprovalsQueue from './ApprovalsQueue';
import ModerationQueue from './ModerationQueue';

type View = 'flags' | 'posts' | 'approvals';

/** The Moderation queue tab: what the automatic checks flagged or held, and the posts, resources and events that
 * wait for approval. Reports from members are in the Reports tab. */
export default function ModerationPanel({ flags, postCount, resourceCount, eventCount }: {
  flags?: number; postCount?: number; resourceCount?: number; eventCount?: number;
}) {
  const [params, setParams] = useSearchParams();
  const asked = params.get('view');
  const view: View = asked === 'approvals' || asked === 'posts' ? asked : 'flags';
  const submissions = (resourceCount ?? 0) + (eventCount ?? 0);
  const pill = (active: boolean) => `px-4 py-1.5 rounded-full text-sm font-medium transition-colors cursor-pointer ${
    active ? 'bg-primary-color text-primary-foreground' : 'text-muted-foreground hover:text-foreground'}`;
  const show = (next: View) => setParams(next === 'flags' ? {} : { tab: 'moderation', view: next }, { replace: true });

  return (
    <div className="space-y-4">
      <div className="inline-flex flex-wrap rounded-3xl border border-[hsl(var(--border))] p-1" role="tablist" aria-label="Moderation queue">
        <button role="tab" aria-selected={view === 'flags'} onClick={() => show('flags')} className={pill(view === 'flags')}>
          Flagged content{flags ? ` (${flags})` : ''}
        </button>
        <button role="tab" aria-selected={view === 'posts'} onClick={() => show('posts')} className={pill(view === 'posts')}>
          New posts{postCount ? ` (${postCount})` : ''}
        </button>
        <button role="tab" aria-selected={view === 'approvals'} onClick={() => show('approvals')} className={pill(view === 'approvals')}>
          Resources & events{submissions ? ` (${submissions})` : ''}
        </button>
      </div>
      {view === 'approvals'
        ? <ApprovalsQueue resourceCount={resourceCount} eventCount={eventCount} />
        : <ModerationQueue key={view} source={view === 'posts' ? 'approval' : 'auto_filter'} />}
    </div>
  );
}
