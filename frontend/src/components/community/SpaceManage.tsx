import { useRef, useState, type FormEvent, type ReactNode } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Copy, Loader2 } from 'lucide-react';
import { toast } from 'sonner';
import { Avatar, AvatarFallback, AvatarImage } from '../ui/avatar';
import { Badge } from '../ui/badge';
import { Button } from '../ui/button';
import { Card } from '../ui/card';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Skeleton } from '../ui/skeleton';
import { Switch } from '../ui/switch';
import { Textarea } from '../ui/textarea';
import {
  useChangeSettings, useCloseSpace, useDecidePost, useDecideRequest, useFinishGroup, useNewInvite, useResumeGroup, useSetPicture, useSpaceRequests, useStopInvite, useWaitingPosts,
} from '../../hooks/useCommunitySpaces';
import { useAuthContext } from '../../contexts/AuthContext';
import type { Space, SpaceColour, SpaceSection, SpaceSettings, WaitingPost } from '../../services/communitySpaceService';
import { pictureUrl } from '../../utils/pictureUrl';
import { isAdmin } from '../../utils/userTypes';
import { ConfirmDialog } from './ConfirmDialog';
import { JointPartners } from './JointPartners';
import { LanguageSelect } from './LanguageSelect';
import { VerifiedHcpBadge } from './ModerationBadges';
import { PostFiles } from './PostFiles';
import { PublishOrNot } from './PublishOrNot';
import { ReceivedShares } from './ReceivedShares';
import { ReportedPosts } from './ReportedPosts';
import { SpaceAccessFields } from './SpaceAccessFields';
import { SpaceBanner } from './SpaceBanner';
import { aboveOf, COLOURS, kindOf, today } from './spaceInfo';
import { SpaceLogo } from './SpaceLogo';
import { initials } from './SpaceMembers';
import { WaitingItems } from './WaitingItems';

function Section({ title, text, children }: { title: string; text?: string; children: ReactNode }) {
  return (
    <Card className="space-y-4 p-6">
      <div>
        <h2 className="text-lg font-semibold">{title}</h2>
        {text && <p className="text-sm text-muted-foreground">{text}</p>}
      </div>
      {children}
    </Card>
  );
}

/** The work of its moderators (what members sent in) and its admins (everything else). */
export function SpaceManage({ space }: { space: Space }) {
  const { user } = useAuthContext();
  return (
    <div className="space-y-6">
      <WaitingPosts space={space} />
      <Section title="Reported posts, replies and messages" text="The VOCHE Team sees them too: whoever is first decides. The team alone decides about self-harm, side effects, medical advice, and what our automatic check found.">
        <ReportedPosts space={space} />
      </Section>
      <Section title="Events and resources to check" text="They appear once one of you publishes them. The member gets a notification."><WaitingItems space={space} /></Section>
      {space.visibility !== 'hidden' && (
        <Section title="Shared by other communities" text="They want to show something here. Your members can then open it, but it stays in the community it comes from, with its replies.">
          <ReceivedShares community={space.slug} back={{ path: `/community/${space.slug}?tab=manage`, name: space.name }} />
        </Section>
      )}
      {space.can_manage && space.is_joint && (
        <Section title="Who runs it" text="The admins of each of these communities can do here what an owner can."><JointPartners space={space} /></Section>
      )}
      {space.can_manage && <><Requests space={space} /><Settings space={space} /></>}
      {space.can_manage && space.is_group && <Finish space={space} />}
      {/* While several communities run a joint space, none closes it for the others */}
      {(isAdmin(user) || (space.can_name_admins && (space.is_joint ? space.partners.length < 2 : !!space.parent_slug))) && <Close space={space} />}
    </div>
  );
}

function WaitingPosts({ space }: { space: Space }) {
  const { data = [], isLoading, error } = useWaitingPosts(space.slug);
  return (
    <Section title="Posts and replies to read" text="A post, and a reply with files, appears once one of you publishes it. What our automatic check flags goes to the VOCHE Team.">
      {isLoading ? <Skeleton className="h-20 w-full" /> : error ? <p role="alert" className="text-sm">The posts could not be loaded. Please try again later.</p>
        : data.length === 0 ? <p className="text-sm text-muted-foreground">Nothing is waiting.</p>
          : <ul className="space-y-4">{data.map(post => <WaitingPostItem key={post.comment_id ?? post.post_id} slug={space.slug} post={post} />)}</ul>}
    </Section>
  );
}

function WaitingPostItem({ slug, post }: { slug: string; post: WaitingPost }) {
  const decide = useDecidePost(slug);
  const id = post.comment_id ?? post.post_id;
  return (
    <li className="space-y-3 rounded-lg border border-border p-4">
      <div>
        <h3 className="break-words font-semibold"><Link to={`/community/${post.community_id}/posts/${post.post_id}`} className="hover:underline">{post.comment_id ? `Reply in "${post.title}"` : post.title}</Link></h3>
        <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          {post.author_name ?? 'Anonymous'} · {new Date(post.created_at).toLocaleDateString()}{!post.comment_id && ` · ${post.post_type}`}
          {post.was_edited && <Badge variant="secondary">Changed after it was published</Badge>}
        </div>
      </div>
      <p className="max-h-60 overflow-y-auto whitespace-pre-wrap break-words text-sm" tabIndex={0}>{post.content}</p>
      <PostFiles files={post.files} communityId={post.community_id} postId={post.post_id} />
      <PublishOrNot
        id={id} title={post.comment_id ? `the reply in ${post.title}` : post.title} pending={decide.isPending}
        onDecide={(publish, reason) => decide.mutate({ itemId: id, publish, reason: reason || undefined })}
      />
    </li>
  );
}

function Requests({ space }: { space: Space }) {
  const { data, isLoading, error } = useSpaceRequests(space.slug);
  const decide = useDecideRequest(space.slug);
  const newInvite = useNewInvite(space.slug);
  const stopInvite = useStopInvite(space.slug);
  if (isLoading) return <Skeleton className="h-40 w-full rounded-xl" />;
  if (error || !data) return <p role="alert" className="text-sm">The requests could not be loaded. Please try again later.</p>;

  const link = data.invite && `${window.location.origin}/community/${space.slug}?invite=${data.invite.token}`;
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(link!);
      toast.success('Link copied');
    } catch {
      toast.error('Could not copy it. Please select the link and copy it yourself.');
    }
  };

  return (
    <>
      <Section title="Requests to join">
        {data.requests.length === 0 ? <p className="text-sm text-muted-foreground">Nobody is waiting.</p> : (
          <ul className="space-y-3">
            {data.requests.map(person => (
              <li key={person.user_id} className="flex flex-wrap items-center gap-3 rounded-lg border border-border p-4">
                <Avatar><AvatarImage src={pictureUrl(person.avatar)} /><AvatarFallback className="bg-primary-muted text-xs font-bold text-primary">{initials(person.display_name)}</AvatarFallback></Avatar>
                <div className="min-w-[160px] flex-1">
                  <p className="flex flex-wrap items-center gap-2 break-words font-medium">{person.display_name}<VerifiedHcpBadge show={person.is_verified_hcp} /></p>
                  {person.note && <p className="whitespace-pre-wrap break-words text-sm text-muted-foreground">{person.note}</p>}
                  <p className="text-xs text-muted-foreground">Asked on {new Date(person.asked_at).toLocaleDateString()}</p>
                </div>
                <div className="flex gap-2">
                  <Button size="sm" className="cursor-pointer" disabled={decide.isPending} aria-label={`Accept ${person.display_name}`} onClick={() => decide.mutate({ userId: person.user_id, accept: true })}>Accept</Button>
                  <Button size="sm" variant="outline" className="cursor-pointer" disabled={decide.isPending} aria-label={`Decline ${person.display_name}`} onClick={() => decide.mutate({ userId: person.user_id, accept: false })}>Decline</Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Section>
      <Section title="Invitation link" text="Anyone with this link and a VOCHE account comes in at once, without asking. Send it only to people you know.">
        {link && data.invite ? (
          <>
            <div className="flex flex-wrap gap-2">
              <Input readOnly value={link} aria-label="Invitation link" onFocus={e => e.target.select()} className="min-w-[min(200px,100%)] flex-1" />
              <Button className="cursor-pointer gap-2" onClick={copy}><Copy size={16} />Copy</Button>
            </div>
            <p className="text-sm text-muted-foreground">It works until {new Date(data.invite.expires_at).toLocaleDateString()}. A new link stops this one.</p>
            <div className="flex flex-wrap gap-2">
              <Button variant="outline" className="cursor-pointer" disabled={newInvite.isPending} onClick={() => newInvite.mutate()}>Make a new link</Button>
              <Button variant="outline" className="cursor-pointer" disabled={stopInvite.isPending} onClick={() => stopInvite.mutate()}>Stop this link</Button>
            </div>
          </>
        ) : (
          <Button className="cursor-pointer" disabled={newInvite.isPending} onClick={() => newInvite.mutate()}>Make an invitation link</Button>
        )}
      </Section>
    </>
  );
}

/** The buttons to add, change and remove the logo or the banner. */
function PictureButtons({ space, picture, hint }: { space: Space; picture: 'logo' | 'banner'; hint: string }) {
  const change = useSetPicture(space.slug, picture);
  const picker = useRef<HTMLInputElement>(null);
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-2">
        <input
          ref={picker} type="file" accept="image/png,image/jpeg,image/webp" className="hidden" aria-hidden="true" tabIndex={-1}
          onChange={e => { const file = e.target.files?.[0]; e.target.value = ''; if (file) change.mutate(file); }}
        />
        <Button type="button" variant="outline" className="cursor-pointer gap-2" disabled={change.isPending} onClick={() => picker.current?.click()}>
          {change.isPending && <Loader2 size={16} className="animate-spin" />}{space[picture] ? `Change the ${picture}` : `Add a ${picture}`}
        </Button>
        {space[picture] && (
          <Button type="button" variant="outline" className="cursor-pointer" aria-label={`Remove the ${picture}`} disabled={change.isPending} onClick={() => change.mutate(null)}>Remove it</Button>
        )}
      </div>
      <p className="text-xs text-muted-foreground">{hint}</p>
    </div>
  );
}

const SECTIONS: Record<SpaceSection, { label: string; hint?: string }> = {
  discussions: { label: 'Discussions' },
  events: { label: 'Events' },
  resources: { label: 'Resources' },
  members: { label: 'Members', hint: 'Without it, only the moderators can see who is in it.' },
};

function Settings({ space }: { space: Space }) {
  const { user } = useAuthContext();
  const canRename = !!space.parent_slug || space.is_joint || isAdmin(user);
  // People who work together always see who is in it
  const sections = (Object.keys(SECTIONS) as SpaceSection[]).filter(section => !space.is_group || section !== 'members');
  const [form, setForm] = useState<SpaceSettings>({
    name: canRename ? space.name : undefined,
    due_on: space.is_group ? space.due_on ?? null : undefined,
    description: space.description ?? '', rules: space.rules ?? '', colour: space.colour, visibility: space.visibility, joining: space.joining,
    members_can_share: space.members_can_share, sections_off: space.sections_off, has_chat: space.has_chat, language: space.language,
  });
  const save = useChangeSettings(space.slug);
  const set = <Key extends keyof SpaceSettings>(key: Key, value: SpaceSettings[Key]) => setForm(old => ({ ...old, [key]: value }));

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!save.isPending) save.mutate(form);
  };

  return (
    <Section title="Settings">
      <div className="flex flex-wrap items-center gap-4">
        <SpaceLogo space={space} className="h-16 w-16 text-base" />
        <PictureButtons space={space} picture="logo" hint="PNG, JPG or WebP. Everyone who opens the logo's address can see it." />
      </div>
      <div className="space-y-3">
        {space.banner && <SpaceBanner space={space} className="rounded-xl" />}
        <PictureButtons
          space={space} picture="banner"
          hint="A wide picture for the top of the page: we use the middle of it, four times as wide as it is high. Choose one without words, because they are hard to read on a phone. Everyone who opens its address can see it."
        />
      </div>
      <form onSubmit={handleSubmit} className="space-y-5">
        {canRename && (
          <div className="space-y-2">
            <Label htmlFor="space-name">Name</Label>
            <Input id="space-name" required minLength={3} maxLength={100} value={form.name} onChange={e => set('name', e.target.value)} />
          </div>
        )}
        <div className="space-y-2">
          <Label htmlFor="space-description">{space.is_group ? 'What it should get done' : 'Description'}</Label>
          <Textarea id="space-description" required value={form.description} onChange={e => set('description', e.target.value)} maxLength={1000} className="min-h-[90px]" />
        </div>
        {space.is_group && (
          <div className="space-y-2">
            <Label htmlFor="space-due">Target date (you can leave this empty)</Label>
            {/* An earlier date that is already there stays allowed */}
            <Input id="space-due" type="date" min={space.due_on && space.due_on < today() ? space.due_on : today()} className="w-48" value={form.due_on ?? ''} onChange={e => set('due_on', e.target.value || null)} />
          </div>
        )}
        <div className="space-y-2">
          <Label htmlFor="space-rules">Rules (people read them before they join)</Label>
          <Textarea id="space-rules" value={form.rules} onChange={e => set('rules', e.target.value)} maxLength={5000} className="min-h-[90px]" />
        </div>
        <SpaceAccessFields
          id="space" visibility={form.visibility} joining={form.joining} canHide={!space.is_joint} above={aboveOf(space)}
          onChange={access => setForm(old => ({ ...old, ...access }))}
        />
        {form.visibility === 'hidden' ? space.visibility !== 'hidden' && (
          <p className="text-sm" role="status">Nothing in a hidden {kindOf(space)} can be shared. When you save this, what it shared with others and what others shared with it is taken out.</p>
        ) : (
          <div className="flex items-start justify-between gap-4">
            <div className="min-w-0 space-y-1">
              <Label htmlFor="space-sharing">Members can share with other communities</Label>
              <p id="space-sharing-hint" className="text-xs text-muted-foreground">
                Their own posts, events and resources. The admins can always share events and resources. A moderator of the other community has to accept each one.
              </p>
            </div>
            <Switch id="space-sharing" aria-describedby="space-sharing-hint" checked={form.members_can_share} onCheckedChange={on => set('members_can_share', on)} />
          </div>
        )}
        <fieldset className="space-y-3">
          <legend className="text-sm font-medium">Sections</legend>
          <p className="text-xs text-muted-foreground">
            What you switch off is no longer on this page, and nobody can add anything to it. Nothing is deleted: people can still open what is there with its
            own link, and it is back when you switch it on again.
          </p>
          <div className="grid gap-3 sm:grid-cols-2">
            {sections.map(section => (
              <div key={section} className="flex items-start justify-between gap-4 rounded-lg border border-border p-3">
                <div className="min-w-0 space-y-1">
                  <Label htmlFor={`space-${section}`}>{SECTIONS[section].label}</Label>
                  {SECTIONS[section].hint && <p id={`space-${section}-hint`} className="text-xs text-muted-foreground">{SECTIONS[section].hint}</p>}
                </div>
                <Switch
                  id={`space-${section}`} aria-describedby={SECTIONS[section].hint && `space-${section}-hint`} checked={!form.sections_off.includes(section)}
                  onCheckedChange={on => setForm(old => ({ ...old, sections_off: on ? old.sections_off.filter(other => other !== section) : [...old.sections_off, section] }))}
                />
              </div>
            ))}
          </div>
        </fieldset>
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0 space-y-1">
            <Label htmlFor="space-chat">Chat</Label>
            <p id="space-chat-hint" className="text-xs text-muted-foreground">
              One chat for everyone in it, without company accounts. Nobody approves a message before it appears, but the moderators can delete it.
              While it is off, nobody can open the chat. Its messages are kept for when it is on again.
            </p>
          </div>
          <Switch id="space-chat" aria-describedby="space-chat-hint" checked={form.has_chat} onCheckedChange={on => set('has_chat', on)} />
        </div>
        <div className="space-y-2">
          <Label htmlFor="space-language">Language</Label>
          <LanguageSelect id="space-language" hint="space-language-hint" value={form.language} onChange={language => set('language', language)} />
          <p id="space-language-hint" className="text-xs text-muted-foreground">The one most people write in. If it isn't English, people see it before they join.</p>
        </div>
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">Colour</legend>
          <div className="flex flex-wrap gap-2">
            {(Object.keys(COLOURS) as SpaceColour[]).map(key => (
              <label key={key} className={`flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 text-sm focus-within:ring-2 focus-within:ring-ring ${form.colour === key ? 'border-primary-color font-semibold' : 'border-border'}`}>
                <input type="radio" name="space-colour" value={key} checked={form.colour === key} onChange={() => set('colour', key)} className="sr-only" />
                <span aria-hidden="true" className={`h-4 w-4 rounded-full border border-white/30 ${COLOURS[key].background}`} />{COLOURS[key].label}
              </label>
            ))}
          </div>
        </fieldset>
        <Button type="submit" className="cursor-pointer gap-2" disabled={save.isPending || !form.description.trim()}>
          {save.isPending && <Loader2 size={16} className="animate-spin" />}Save the settings
        </Button>
      </form>
    </Section>
  );
}

/** Only for a working group: its work is done, or goes on after all. */
function Finish({ space }: { space: Space }) {
  const [outcome, setOutcome] = useState('');
  const finish = useFinishGroup(space.slug);
  const resume = useResumeGroup(space.slug);
  if (space.finished_at) {
    return (
      <Section title="Go on with this working group" text="Its members can write in it again, and get a notification. What you wrote about its result is deleted.">
        <Button variant="outline" className="cursor-pointer" disabled={resume.isPending} onClick={() => resume.mutate()}>Go on with it</Button>
      </Section>
    );
  }
  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!finish.isPending) finish.mutate(outcome.trim());
  };
  return (
    <Section title="Finish this working group" text="When the work is done. Its members can still read everything, but nobody can write in it any more. They get a notification.">
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="space-y-2">
          <Label htmlFor="group-outcome">What came out of it (you can leave this empty)</Label>
          <Textarea id="group-outcome" value={outcome} onChange={e => setOutcome(e.target.value)} maxLength={1000} className="min-h-[80px]" aria-describedby="group-outcome-hint" />
          <p id="group-outcome-hint" className="text-xs text-muted-foreground">Everyone who can see that the working group exists can read this.</p>
        </div>
        <Button type="submit" variant="outline" className="cursor-pointer gap-2" disabled={finish.isPending}>
          {finish.isPending && <Loader2 size={16} className="animate-spin" />}Finish it
        </Button>
      </form>
    </Section>
  );
}

/** A committee or a working group: what it is in stays. A whole community: only a VOCHE admin closes it. A joint space: the
 * last community that runs it. */
function Close({ space }: { space: Space }) {
  const [asking, setAsking] = useState(false);
  const navigate = useNavigate();
  const close = useCloseSpace(space.slug, () => navigate(space.parent_slug ? `/community/${space.parent_slug}?tab=${space.is_group ? 'groups' : 'committees'}` : '/community'));
  const above = space.is_joint ? 'one of the communities that run it' : space.parent_name;
  const inside = [space.committee_count > 0 && 'committees', space.group_count > 0 && 'working groups'].filter(Boolean).join(' and ');
  return (
    <Section
      title={`Close this ${kindOf(space)}`}
      text={`Nobody can open it any more, and its members get a notification. Nothing is deleted: ${space.visibility === 'hidden' || !above ? 'a VOCHE admin' : `an admin of ${above}`} can open it again.`}
    >
      <Button variant="outline" className="cursor-pointer" onClick={() => setAsking(true)}>Close it</Button>
      <ConfirmDialog
        open={asking} title={`Close ${space.name}?`} yes="Yes, close it" pending={close.isPending} onClose={() => setAsking(false)}
        onYes={() => close.mutate(undefined, { onError: () => setAsking(false) })}
        text={`Its ${space.has_chat ? 'chat, ' : ''}discussions, events and resources disappear for everyone, also for people who registered for its events.${inside && ` Its ${inside} are closed with it.`}`}
      />
    </Section>
  );
}
