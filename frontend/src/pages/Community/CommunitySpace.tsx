import { Fragment, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { ArrowLeft, CalendarClock, CircleCheck, Handshake, Languages, MessageSquare, MessageSquareOff, Plus, SearchX, Users } from 'lucide-react';
import { ConfirmDialog } from '../../components/community/ConfirmDialog';
import { JoinPanel } from '../../components/community/JoinPanel';
import { NewPostDialog } from '../../components/community/NewPostDialog';
import { PostCard } from '../../components/community/PostCard';
import { ReportModal, type ReportTarget } from '../../components/community/ReportModal';
import { aboveOf, dayText, kindOf, progressOf, ROLES, VISIBILITIES, whoSees } from '../../components/community/spaceInfo';
import { SpaceCommittees } from '../../components/community/SpaceCommittees';
import { SpaceEvents } from '../../components/community/SpaceEvents';
import { SpaceJoint } from '../../components/community/SpaceJoint';
import { SpaceBanner } from '../../components/community/SpaceBanner';
import { SpaceLogo } from '../../components/community/SpaceLogo';
import { SpaceManage } from '../../components/community/SpaceManage';
import { SpaceMembers } from '../../components/community/SpaceMembers';
import { SpaceResources } from '../../components/community/SpaceResources';
import { Conversation } from '../../components/messaging/Conversation';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../../components/ui/select';
import { Skeleton } from '../../components/ui/skeleton';
import { useAuthContext } from '../../contexts/AuthContext';
import { useCommunityPosts } from '../../hooks/useCommunity';
import { useLeaveSpace, usePinPost, useSpace } from '../../hooks/useCommunitySpaces';
import { useChats } from '../../hooks/useMessaging';
import type { Space, SpaceSection } from '../../services/communitySpaceService';
import { usePageTitle } from '../../utils/pageTitle';
import { count } from '../../utils/count';
import { languageName } from '../../utils/places';
import ViewSwitch, { type View } from '../Staff/ViewSwitch';

type Tab = 'chat' | 'discussions' | 'events' | 'resources' | 'committees' | 'groups' | 'joint' | 'members' | 'about' | 'manage';

/** They stand on their own: someone may join one of those without joining this community */
const OTHERS: Tab[] = ['committees', 'groups', 'joint'];

/** The home of one community (/community/ida), of a committee or working group inside one, or of a joint space. */
export default function CommunitySpace() {
  const { slug = '' } = useParams<{ slug: string }>();
  const [params, setParams] = useSearchParams();
  const { isAuthenticated, user } = useAuthContext();
  const invite = params.get('invite') ?? undefined;
  const { data: space, isLoading, error } = useSpace(slug, invite);
  const [leaving, setLeaving] = useState(false);
  const leave = useLeaveSpace(slug);
  const chats = useChats(!!space?.chat_id);
  usePageTitle(space?.name);

  const back = (
    <Link
      to={space?.parent_slug ? `/community/${space.parent_slug}?tab=${space.is_group ? 'groups' : 'committees'}` : '/community'}
      className="inline-flex items-center gap-2 text-sm font-medium text-muted-foreground hover:text-primary-color"
    >
      <ArrowLeft size={16} className="shrink-0" aria-hidden="true" />{space?.parent_name ?? 'All communities'}
    </Link>
  );

  if (isLoading) {
    return <div className="container mx-auto max-w-5xl space-y-6 p-4 md:p-8"><Skeleton className="h-5 w-40" /><Skeleton className="h-44 w-full rounded-2xl" /><Skeleton className="h-64 w-full rounded-xl" /></div>;
  }
  const missing = (error as { status?: number } | null)?.status === 404; // also while it was open: closed, or hidden from them
  if (!space || missing) {
    return (
      <div className="container mx-auto max-w-5xl space-y-6 p-4 md:p-8">
        {back}
        <Card className="space-y-3 border-dashed p-10 text-center">
          <SearchX size={48} className="mx-auto text-muted-foreground opacity-50" aria-hidden="true" />
          <h1 className="text-xl font-semibold">{missing ? 'Community not found' : 'This community could not be loaded'}</h1>
          <p className="mx-auto max-w-md text-muted-foreground">
            {!missing ? 'Please check your internet connection and try again.'
              : invite ? 'This invitation link no longer works. Ask the person who sent it for a new one.'
                : `The address may be wrong, or only its members can see it.${isAuthenticated ? '' : ' If you are a member, sign in first.'}`}
          </p>
        </Card>
      </div>
    );
  }

  const isIn = space.my_status === 'active';
  const waiting = space.waiting_posts + space.waiting_items + space.waiting_shares + space.waiting_requests + space.waiting_reports;
  const canHold = space.can_manage && space.visibility !== 'hidden'; // committees and working groups
  const isOn = (section: SpaceSection) => !space.sections_off.includes(section);
  const views: View<Tab>[] = [
    ...(space.can_read ? [
      { id: 'discussions' as const, label: 'Discussions' }, { id: 'events' as const, label: 'Events' }, { id: 'resources' as const, label: 'Resources' },
    ].filter(({ id }) => isOn(id)) : []),
    ...(space.chat_id ? [{ id: 'chat' as const, label: 'Chat', waiting: chats.data?.find(chat => chat.id === space.chat_id)?.unread }] : []),
    ...(space.committee_count > 0 || (canHold && !space.parent_slug && !space.is_joint) ? [{ id: 'committees' as const, label: 'Committees' }] : []),
    ...(space.group_count > 0 || (canHold && !space.is_group) ? [{ id: 'groups' as const, label: 'Working groups' }] : []),
    ...(space.joint_count > 0 || (canHold && !space.parent_slug && !space.is_joint) ? [{ id: 'joint' as const, label: 'Joint spaces', waiting: space.waiting_joint }] : []),
    // Some people look after it without being in it: the VOCHE Team, and the admins of what it is in or who runs it
    ...((isIn && isOn('members')) || space.can_moderate ? [{ id: 'members' as const, label: 'Members' }] : []),
    { id: 'about', label: 'About' },
    ...(space.can_moderate ? [{ id: 'manage' as const, label: 'Manage', waiting }] : []),
  ];
  // Who isn't in it yet sees first what it is, and how to join
  const first = views.find(({ id }) => !OTHERS.includes(id))!.id;
  const tab = views.find(view => view.id === params.get('tab'))?.id ?? first;
  const { label, icon: Icon } = VISIBILITIES[space.visibility];
  const progress = progressOf(space);
  const ProgressIcon = space.finished_at ? CircleCheck : CalendarClock;

  return (
    <div className="container mx-auto max-w-5xl space-y-6 p-4 animate-in fade-in duration-300 md:p-8">
      {back}
      <Card className="overflow-hidden p-0">
        <SpaceBanner space={space} />
        <div className="flex flex-wrap items-start gap-5 p-6">
          <SpaceLogo space={space} className="h-20 w-20 text-xl" />
          <div className="min-w-[min(220px,100%)] flex-1 space-y-2">
            <h1 className="break-words text-2xl font-semibold tracking-tight md:text-3xl">{space.name}</h1>
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted-foreground">
              <span className="flex items-center gap-1.5"><Icon size={16} aria-hidden="true" />{label}</span>
              <span className="flex items-center gap-1.5"><Users size={16} aria-hidden="true" />{count(space.member_count, 'member')}</span>
              {space.language !== 'en' && <span className="flex items-center gap-1.5"><Languages size={16} aria-hidden="true" />{languageName(space.language)}</span>}
              {progress && <span className="flex items-center gap-1.5"><ProgressIcon size={16} aria-hidden="true" />{progress}</span>}
              {isIn && space.my_role && <span>Your role: <strong className="text-foreground">{ROLES[space.my_role].label}</strong>{space.guest_until && ` until ${dayText(`${space.guest_until}T00:00`)}`}</span>}
            </div>
            {space.is_joint && (
              <p className="flex items-start gap-1.5 text-sm text-muted-foreground">
                <Handshake size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
                <span className="min-w-0 break-words">
                  Run by {space.partners.map(({ slug: address, name }, index) => (
                    <Fragment key={address}>
                      {index > 0 && (index === space.partners.length - 1 ? ' and ' : ', ')}
                      <Link to={`/community/${address}`} className="font-medium text-primary-color hover:underline">{name}</Link>
                    </Fragment>
                  ))}
                </span>
              </p>
            )}
          </div>
          {isIn && <Button variant="outline" size="sm" className="cursor-pointer" onClick={() => setLeaving(true)}>Leave</Button>}
        </div>
      </Card>

      {space.finished_at && (
        <Card className="space-y-1 p-6">
          <h2 className="flex items-center gap-2 text-lg font-semibold"><CircleCheck size={20} className="shrink-0" aria-hidden="true" />This working group is finished</h2>
          {space.outcome && <p className="whitespace-pre-wrap break-words">{space.outcome}</p>}
          {space.can_read && <p className="text-sm text-muted-foreground">You can still read everything in it, but nobody can add anything.</p>}
        </Card>
      )}

      {isIn && space.muted_until && (
        <Card className="space-y-1 p-6">
          <h2 className="flex items-center gap-2 text-lg font-semibold"><MessageSquareOff size={20} className="shrink-0" aria-hidden="true" />You are muted here until {dayText(space.muted_until)}</h2>
          <p className="text-sm text-muted-foreground">You can read everything, but not write. Your notifications say why. If you think this is wrong, the <Link to="/code-of-conduct#breaking-the-rules" className="text-primary-color underline">Code of Conduct</Link> says what you can do.</p>
        </Card>
      )}

      {!isIn && !OTHERS.includes(tab) && <JoinPanel key={space.my_status ?? 'none'} space={space} invite={invite} />}

      <ViewSwitch
        views={views} view={tab} label={`Parts of this ${kindOf(space)}`}
        onChange={id => setParams(id === first ? {} : { tab: id }, { replace: true })}
      />
      {tab === 'discussions' && <Discussions space={space} />}
      {tab === 'events' && <SpaceEvents space={space} />}
      {tab === 'resources' && <SpaceResources space={space} />}
      {tab === 'chat' && space.chat_id && (
        <div className="space-y-2">
          <Card className="h-[65vh] min-h-[380px] overflow-hidden p-0"><Conversation chatId={space.chat_id} myId={user?.id} /></Card>
          <p className="text-xs text-muted-foreground">Only the people in this {kindOf(space)} can read the chat and open its files. Company accounts are not in it. A message appears at once: nobody approves it first.</p>
        </div>
      )}
      {tab === 'committees' && <SpaceCommittees space={space} />}
      {tab === 'groups' && <SpaceCommittees space={space} groups />}
      {tab === 'joint' && <SpaceJoint space={space} />}
      {tab === 'members' && <SpaceMembers space={space} />}
      {tab === 'about' && <About space={space} />}
      {tab === 'manage' && <SpaceManage space={space} />}

      <ConfirmDialog
        open={leaving}
        title={`Leave ${space.name}?`}
        text={`What you wrote stays.${space.chat_id ? ' You also leave its chat.' : ''}${space.visibility === 'public' ? '' : ' You can no longer see the discussions, events and resources.'}${space.joining === 'open' ? '' : ' To come back, you need a yes from an admin or an invitation link.'}`}
        yes="Yes, leave"
        no="Stay"
        pending={leave.isPending}
        onClose={() => setLeaving(false)}
        onYes={() => leave.mutate('leave', { onSettled: () => setLeaving(false) })}
      />
    </div>
  );
}

function About({ space }: { space: Space }) {
  return (
    <Card className="space-y-5 p-6">
      <div className="space-y-1">
        <h2 className="text-lg font-semibold">{space.is_group ? 'What it should get done' : `About this ${kindOf(space)}`}</h2>
        <p className="whitespace-pre-wrap break-words text-muted-foreground">{space.description || 'Its admins have not written a description yet.'}</p>
      </div>
      {space.rules && (space.my_status === 'active' || space.can_moderate) && ( // the others read them where they join
        <div className="space-y-1">
          <h2 className="text-lg font-semibold">Its rules</h2>
          <p className="whitespace-pre-wrap break-words text-muted-foreground">{space.rules}</p>
        </div>
      )}
      <p className="text-sm text-muted-foreground">
        {whoSees(space.visibility, aboveOf(space))} The <Link to="/code-of-conduct" className="text-primary-color underline">Code of Conduct</Link> of VOCHE applies here too.
        {space.visibility !== 'public' && ' The VOCHE Team can also read it, to keep it safe.'}
        {space.visibility !== 'hidden' && ' A post, event or resource can be shared with other communities. Only the person who wrote a post can share it.'}
        {space.has_chat && ' Only the people in it can read its chat. Company accounts are not in the chat.'}
      </p>
    </Card>
  );
}

function Discussions({ space }: { space: Space }) {
  const { isAuthenticated, openAuthModal } = useAuthContext();
  const [page, setPage] = useState(1);
  const [sort, setSort] = useState('recent');
  const [writing, setWriting] = useState(false);
  const [reportTarget, setReportTarget] = useState<ReportTarget | null>(null);
  const [reported, setReported] = useState<string[]>([]);
  const { data, isLoading, error } = useCommunityPosts(space.community_id, { page, limit: 10, sort });
  const pin = usePinPost(space.slug);
  const posts = data?.data ?? [];
  const pages = data?.meta?.pages ?? 1;

  const report = (id: string) => {
    if (isAuthenticated) setReportTarget({ type: 'post', id });
    else openAuthModal('Sign in to your Voche account to report inappropriate content.');
  };
  const turnTo = (next: number) => {
    setPage(next);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Select value={sort} onValueChange={value => { setSort(value); setPage(1); }}>
          <SelectTrigger aria-label="Sort discussions" className="w-[180px] bg-background"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="recent">Most Recent</SelectItem>
            <SelectItem value="popular">Most Popular</SelectItem>
            <SelectItem value="replies">Most Replies</SelectItem>
          </SelectContent>
        </Select>
        {space.can_write && <Button className="cursor-pointer gap-2" onClick={() => setWriting(true)}><Plus size={18} />Start a discussion</Button>}
      </div>

      {isLoading ? <Skeleton className="h-48 w-full rounded-xl" /> : error ? (
        <Card role="alert" className="p-10 text-center text-muted-foreground">The discussions could not be loaded. Please try again later.</Card>
      ) : posts.length === 0 ? (
        <Card className="space-y-2 border-dashed p-10 text-center">
          <MessageSquare size={40} className="mx-auto text-muted-foreground opacity-40" aria-hidden="true" />
          <h2 className="font-medium">No discussions yet</h2>
          <p className="text-sm text-muted-foreground">{space.can_write ? 'Be the first to start one.' : 'Come back later.'}</p>
        </Card>
      ) : posts.map(post => (
        <PostCard
          key={post.post_id} post={post} space={space}
          onReport={reported.includes(post.post_id) ? undefined : () => report(post.post_id)}
          onPin={space.can_moderate && post.community_slug === space.slug && post.moderation_status === 'approved' ? () => pin.mutate({ postId: post.post_id, pinned: !post.is_pinned }) : undefined}
        />
      ))}

      {pages > 1 && (
        <div className="flex items-center justify-center gap-4 py-4">
          <Button variant="outline" className="cursor-pointer" onClick={() => turnTo(page - 1)} disabled={page === 1}>Previous</Button>
          <span className="text-sm font-medium">Page {page} of {pages}</span>
          <Button variant="outline" className="cursor-pointer" onClick={() => turnTo(page + 1)} disabled={page >= pages}>Next</Button>
        </div>
      )}

      <NewPostDialog
        open={writing} onOpenChange={setWriting} onPosted={() => setPage(1)}
        communities={[{ id: space.community_id, name: space.name }]} communityId={space.community_id}
        canAnnounce={space.can_moderate} canBeNews={space.visibility !== 'hidden' && (space.can_manage || space.members_can_share)}
        checkedFirst={space.can_moderate ? undefined : 'A moderator reads'}
      />
      <ReportModal target={reportTarget} onClose={() => setReportTarget(null)} onReported={target => setReported(old => [...old, target.id])} />
    </div>
  );
}
