import { useRef, useState, type FormEvent, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { Copy, Loader2 } from 'lucide-react';
import { toast } from 'sonner';
import { Avatar, AvatarFallback, AvatarImage } from '../ui/avatar';
import { Badge } from '../ui/badge';
import { Button } from '../ui/button';
import { Card } from '../ui/card';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../ui/select';
import { Skeleton } from '../ui/skeleton';
import { Textarea } from '../ui/textarea';
import {
  useChangeSettings, useDecidePost, useDecideRequest, useNewInvite, useSetLogo, useSpaceRequests, useStopInvite, useWaitingPosts,
} from '../../hooks/useCommunitySpaces';
import type { Space, SpaceColour, SpaceJoining, SpaceSettings, SpaceVisibility, WaitingPost } from '../../services/communitySpaceService';
import { pictureUrl } from '../../utils/pictureUrl';
import { VerifiedHcpBadge } from './ModerationBadges';
import { COLOURS, JOINING, VISIBILITIES } from './spaceInfo';
import { SpaceLogo } from './SpaceLogo';
import { initials } from './SpaceMembers';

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

/** The work of its moderators (posts to read) and its admins (everything else). */
export function SpaceManage({ space }: { space: Space }) {
  return (
    <div className="space-y-6">
      <WaitingPosts space={space} />
      {space.can_manage && <><Requests space={space} /><Settings space={space} /></>}
    </div>
  );
}

function WaitingPosts({ space }: { space: Space }) {
  const { data = [], isLoading, error } = useWaitingPosts(space.slug);
  return (
    <Section title="Posts to read" text="A post appears once one of you publishes it. What our automatic check flags goes to the VOCHE Team.">
      {isLoading ? <Skeleton className="h-20 w-full" /> : error ? <p role="alert" className="text-sm">The posts could not be loaded. Please try again later.</p>
        : data.length === 0 ? <p className="text-sm text-muted-foreground">Nothing is waiting.</p>
          : <ul className="space-y-4">{data.map(post => <WaitingPostItem key={post.post_id} slug={space.slug} post={post} />)}</ul>}
    </Section>
  );
}

function WaitingPostItem({ slug, post }: { slug: string; post: WaitingPost }) {
  const [refusing, setRefusing] = useState(false);
  const [reason, setReason] = useState('');
  const decide = useDecidePost(slug);
  const answer = (publish: boolean) => decide.mutate({ postId: post.post_id, publish, reason: publish ? undefined : reason.trim() || undefined });
  return (
    <li className="space-y-3 rounded-lg border border-border p-4">
      <div>
        <h3 className="break-words font-semibold"><Link to={`/community/${post.community_id}/posts/${post.post_id}`} className="hover:underline">{post.title}</Link></h3>
        <p className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          {post.author_name ?? 'Anonymous'} · {new Date(post.created_at).toLocaleDateString()} · {post.post_type}
          {post.was_edited && <Badge variant="secondary">Changed after it was published</Badge>}
        </p>
      </div>
      <p className="max-h-60 overflow-y-auto whitespace-pre-wrap break-words text-sm" tabIndex={0}>{post.content}</p>
      {refusing && (
        <div className="space-y-2">
          <Label htmlFor={`reason-${post.post_id}`}>Why not? The writer reads this. (you can leave it empty)</Label>
          <Textarea id={`reason-${post.post_id}`} value={reason} onChange={e => setReason(e.target.value)} maxLength={500} className="min-h-[70px] resize-none" autoFocus />
        </div>
      )}
      <div className="flex flex-wrap gap-2">
        {refusing ? (
          <>
            <Button size="sm" variant="destructive" className="cursor-pointer" disabled={decide.isPending} onClick={() => answer(false)}>Do not publish</Button>
            <Button size="sm" variant="outline" className="cursor-pointer" disabled={decide.isPending} onClick={() => setRefusing(false)}>Back</Button>
          </>
        ) : (
          <>
            <Button size="sm" className="cursor-pointer" disabled={decide.isPending} onClick={() => answer(true)} aria-label={`Publish ${post.title}`}>Publish</Button>
            <Button size="sm" variant="outline" className="cursor-pointer" disabled={decide.isPending} onClick={() => setRefusing(true)} aria-label={`Do not publish ${post.title}`}>Do not publish</Button>
          </>
        )}
      </div>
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
              <Input readOnly value={link} aria-label="Invitation link" onFocus={e => e.target.select()} className="min-w-[200px] flex-1" />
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

function Settings({ space }: { space: Space }) {
  const [form, setForm] = useState<SpaceSettings>({
    description: space.description ?? '', rules: space.rules ?? '', colour: space.colour, visibility: space.visibility, joining: space.joining,
  });
  const save = useChangeSettings(space.slug);
  const setLogo = useSetLogo(space.slug);
  const picker = useRef<HTMLInputElement>(null);
  const set = <Key extends keyof SpaceSettings>(key: Key, value: SpaceSettings[Key]) => setForm(old => ({ ...old, [key]: value }));
  const hidden = form.visibility === 'hidden';

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!save.isPending) save.mutate({ ...form, joining: hidden ? 'invite' : form.joining });
  };

  return (
    <Section title="Settings">
      <div className="flex flex-wrap items-center gap-4">
        <SpaceLogo space={space} className="h-16 w-16 text-base" />
        <div className="space-y-2">
          <div className="flex flex-wrap gap-2">
            <input
              ref={picker} type="file" accept="image/png,image/jpeg,image/webp" className="hidden" aria-hidden="true" tabIndex={-1}
              onChange={e => { const file = e.target.files?.[0]; e.target.value = ''; if (file) setLogo.mutate(file); }}
            />
            <Button type="button" variant="outline" className="cursor-pointer gap-2" disabled={setLogo.isPending} onClick={() => picker.current?.click()}>
              {setLogo.isPending && <Loader2 size={16} className="animate-spin" />}{space.logo ? 'Change the logo' : 'Add a logo'}
            </Button>
            {space.logo && <Button type="button" variant="outline" className="cursor-pointer" disabled={setLogo.isPending} onClick={() => setLogo.mutate(null)}>Remove it</Button>}
          </div>
          <p className="text-xs text-muted-foreground">PNG, JPG or WebP. Everyone who opens the logo's address can see it.</p>
        </div>
      </div>
      <form onSubmit={handleSubmit} className="space-y-5">
        <div className="space-y-2">
          <Label htmlFor="space-description">Description</Label>
          <Textarea id="space-description" required value={form.description} onChange={e => set('description', e.target.value)} maxLength={1000} className="min-h-[90px]" />
        </div>
        <div className="space-y-2">
          <Label htmlFor="space-rules">Rules (people read them before they join)</Label>
          <Textarea id="space-rules" value={form.rules} onChange={e => set('rules', e.target.value)} maxLength={5000} className="min-h-[90px]" />
        </div>
        <div className="grid gap-5 md:grid-cols-2">
          <div className="space-y-2">
            <Label htmlFor="space-visibility">Who can see it</Label>
            <Select value={form.visibility} onValueChange={value => set('visibility', value as SpaceVisibility)}>
              <SelectTrigger id="space-visibility" aria-describedby="space-visibility-hint"><SelectValue /></SelectTrigger>
              <SelectContent>{(Object.keys(VISIBILITIES) as SpaceVisibility[]).map(key => <SelectItem key={key} value={key}>{VISIBILITIES[key].label}</SelectItem>)}</SelectContent>
            </Select>
            <p id="space-visibility-hint" className="text-xs text-muted-foreground">{VISIBILITIES[form.visibility].hint}</p>
          </div>
          <div className="space-y-2">
            <Label htmlFor="space-joining">How people join</Label>
            <Select value={hidden ? 'invite' : form.joining} onValueChange={value => set('joining', value as SpaceJoining)} disabled={hidden}>
              <SelectTrigger id="space-joining" aria-describedby="space-joining-hint"><SelectValue /></SelectTrigger>
              <SelectContent>{(Object.keys(JOINING) as SpaceJoining[]).map(key => <SelectItem key={key} value={key}>{JOINING[key].label}</SelectItem>)}</SelectContent>
            </Select>
            <p id="space-joining-hint" className="text-xs text-muted-foreground">{JOINING[hidden ? 'invite' : form.joining].hint}</p>
          </div>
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
