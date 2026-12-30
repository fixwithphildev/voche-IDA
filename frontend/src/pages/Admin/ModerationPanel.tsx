import { useSearchParams } from 'react-router-dom';
import { ReceivedShares } from '../../components/community/ReceivedShares';
import { Card } from '../../components/ui/card';
import ApprovalsQueue from './ApprovalsQueue';
import ModerationQueue from './ModerationQueue';
import ProfilesQueue from './ProfilesQueue';

type View = 'flags' | 'posts' | 'approvals' | 'shares' | 'profiles';

/** The Moderation queue tab: what the automatic checks flagged or held, and the posts, resources and events that
 * wait for approval, also what communities want to share with all of VOCHE
 * and who wants to be in the people directory. Reports from members are in the Reports tab. */
export default function ModerationPanel({ flags, postCount, resourceCount, eventCount, shareCount, profileCount }: {
  flags?: number; postCount?: number; resourceCount?: number; eventCount?: number; shareCount?: number; profileCount?: number;
}) {
  const [params, setParams] = useSearchParams();
  const asked = params.get('view');
  const view: View = ['posts', 'approvals', 'shares', 'profiles'].includes(asked ?? '') ? asked as View : 'flags';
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
          New posts and replies{postCount ? ` (${postCount})` : ''}
        </button>
        <button role="tab" aria-selected={view === 'approvals'} onClick={() => show('approvals')} className={pill(view === 'approvals')}>
          Resources & events{submissions ? ` (${submissions})` : ''}
        </button>
        <button role="tab" aria-selected={view === 'shares'} onClick={() => show('shares')} className={pill(view === 'shares')}>
          Shared by communities{shareCount ? ` (${shareCount})` : ''}
        </button>
        <button role="tab" aria-selected={view === 'profiles'} onClick={() => show('profiles')} className={pill(view === 'profiles')}>
          Directory profiles{profileCount ? ` (${profileCount})` : ''}
        </button>
      </div>
      {view === 'profiles' ? <ProfilesQueue /> : view === 'shares' ? (
        <Card className="space-y-4 p-6">
          <div>
            <h2 className="text-lg font-semibold">Shared with all of VOCHE</h2>
            <p className="text-sm text-muted-foreground">What you accept can be read by everyone, also people without an account. It stays in the community it comes from.</p>
          </div>
          <ReceivedShares back={{ path: '/admin?tab=moderation&view=shares', name: 'the moderation queue' }} />
        </Card>
      ) : view === 'approvals'
        ? <ApprovalsQueue resourceCount={resourceCount} eventCount={eventCount} />
        : <ModerationQueue key={view} source={view === 'posts' ? 'approval' : 'auto_filter'} />}
    </div>
  );
}
