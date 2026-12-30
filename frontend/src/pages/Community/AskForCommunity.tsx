import { useState, type FormEvent, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, Loader2, LogIn } from 'lucide-react';
import { ConfirmDialog } from '../../components/community/ConfirmDialog';
import { LanguageSelect } from '../../components/community/LanguageSelect';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { Skeleton } from '../../components/ui/skeleton';
import { Textarea } from '../../components/ui/textarea';
import { useAuthContext } from '../../contexts/AuthContext';
import { useAskForCommunity, useMyCommunityRequests, useTakeBackCommunityRequest } from '../../hooks/useCommunityHosting';
import type { CommunityRequest, CommunityRequestText } from '../../services/communityHostingService';

const EMPTY: CommunityRequestText = { organisation: '', name: '', purpose: '', run_by: '', link: '', language: 'en', membership: 'unsure' };

const MEMBERSHIPS: { value: CommunityRequestText['membership']; label: string }[] = [
  { value: 'yes', label: 'Yes' }, { value: 'no', label: 'No' }, { value: 'unsure', label: "I don't know" },
];

/** /communities/apply: an organisation asks for its own community. A VOCHE admin decides. */
export default function AskForCommunity() {
  const { isAuthenticated, isLoading, openAuthModal } = useAuthContext();
  const mine = useMyCommunityRequests();
  const last = mine.data?.[0];

  return (
    <div className="mx-auto max-w-3xl space-y-6 pb-12">
      <Link to="/community" className="inline-flex items-center gap-2 text-sm font-medium text-muted-foreground hover:text-foreground">
        <ArrowLeft size={16} aria-hidden="true" /> All communities
      </Link>
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">Ask for a community</h1>
        <p className="text-muted-foreground">
          For an organisation, coalition or network that wants its own place on VOCHE. It gets its own page with members, discussions, events and
          resources, and you choose who runs it.
        </p>
        <p className="text-sm text-muted-foreground">
          It is free for members of the Infectious Disease Alliance (IDA). Other organisations pay a yearly fee. We agree on it with you first, and
          you don't pay anything here.
        </p>
      </div>
      {!isAuthenticated && !isLoading ? (
        <Card className="space-y-3 p-8 text-center">
          <p className="font-semibold">Sign in to ask for a community</p>
          <p className="text-sm text-muted-foreground">You become its first owner, so you need an account.</p>
          <Button className="cursor-pointer" onClick={() => openAuthModal('Sign in to your Voche account to ask for a community.')}><LogIn /> Sign in</Button>
        </Card>
      ) : mine.data ? (
        <>
          {last && <Answer request={last} />}
          <RequestForm key={last ? `${last.id} ${last.status}` : 'new'} last={last} />
        </>
      ) : mine.error ? <p role="alert" className="text-muted-foreground">This page could not be loaded. Please try again later.</p>
        : <Skeleton className="h-96 w-full rounded-xl" />}
    </div>
  );
}

function Answer({ request }: { request: CommunityRequest }) {
  const refused = request.status === 'refused';
  const [title, text]: [string, ReactNode] =
    request.status === 'pending' ? [
      `"${request.name}" is waiting for an answer`,
      `Sent on ${new Date(request.submitted_at).toLocaleDateString()}. The VOCHE admins read it, and you get a notification. Until then, you can change it below.`,
    ] : refused ? [
      `"${request.name}" was not accepted`, <>VOCHE wrote: "{request.reason}" You can change your request and send it again.</>,
    ] : request.community_slug ? [
      'Your community is ready', <>Go to <Link to={`/community/${request.community_slug}`} className="font-medium text-primary-color underline">its page</Link>. You can ask for another one below.</>,
    ] : [`"${request.name}" was accepted, but is closed now`, 'Write to the VOCHE Team if you want to open it again.'];
  return (
    <div role="status" className={`rounded-xl border p-4 text-sm ${refused ? 'border-amber-500/40 bg-amber-500/5' : 'border-border bg-muted/30'}`}>
      <p className="break-words font-semibold">{title}</p>
      <p className="break-words text-muted-foreground">{text}</p>
    </div>
  );
}

function RequestForm({ last }: { last?: CommunityRequest }) {
  const waits = last?.status === 'pending';
  const [form, setForm] = useState<CommunityRequestText>(() => {
    if (!last || last.status === 'approved') return EMPTY;
    const { organisation, name, purpose, run_by, link, language, membership } = last;
    return { organisation, name, purpose, run_by, link: link ?? '', language, membership };
  });
  const [takingBack, setTakingBack] = useState(false);
  const ask = useAskForCommunity();
  const takeBack = useTakeBackCommunityRequest();
  const set = (change: Partial<CommunityRequestText>) => setForm(old => ({ ...old, ...change }));
  const ready = form.organisation.trim().length >= 2 && form.name.trim().length >= 3 && !!form.purpose.trim() && !!form.run_by.trim();

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!ask.isPending && ready) ask.mutate({ request: form, isChange: waits });
  };

  return (
    <Card className="p-6">
      <form onSubmit={handleSubmit} className="space-y-6">
        <div className="space-y-2">
          <Label htmlFor="ask-organisation">Your organisation</Label>
          <Input id="ask-organisation" required minLength={2} maxLength={200} value={form.organisation} onChange={e => set({ organisation: e.target.value })} />
        </div>
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">Is it a member of IDA?</legend>
          <div className="flex flex-wrap gap-2">
            {MEMBERSHIPS.map(({ value, label }) => (
              <label key={value} className={`cursor-pointer rounded-lg border px-4 py-2 text-sm focus-within:ring-2 focus-within:ring-ring ${form.membership === value ? 'border-primary-color bg-primary-color/10 font-semibold' : 'border-border'}`}>
                <input type="radio" name="ask-membership" value={value} checked={form.membership === value} onChange={() => set({ membership: value })} className="sr-only" />{label}
              </label>
            ))}
          </div>
        </fieldset>
        <div className="space-y-2">
          <Label htmlFor="ask-link">Its website (you can leave this empty)</Label>
          <Input
            id="ask-link" type="url" inputMode="url" value={form.link} maxLength={300} pattern="https://.+" title="Start the link with https://"
            placeholder="https://www.your-organisation.org" onChange={e => set({ link: e.target.value })}
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="ask-name">Name of the community</Label>
          <Input id="ask-name" required minLength={3} maxLength={100} value={form.name} onChange={e => set({ name: e.target.value })} />
        </div>
        <div className="space-y-2">
          <Label htmlFor="ask-purpose">What it is for</Label>
          <Textarea id="ask-purpose" required maxLength={1000} className="min-h-[90px]" aria-describedby="ask-purpose-hint" value={form.purpose} onChange={e => set({ purpose: e.target.value })} />
          <p id="ask-purpose-hint" className="text-xs text-muted-foreground">Who it is for, and what people will do there. If we say yes, everyone can read this on its page. You can change it later.</p>
        </div>
        <div className="space-y-2">
          <Label htmlFor="ask-run-by">Who will run it</Label>
          <Textarea id="ask-run-by" required maxLength={500} className="min-h-[70px]" aria-describedby="ask-run-by-hint" value={form.run_by} onChange={e => set({ run_by: e.target.value })} />
          <p id="ask-run-by-hint" className="text-xs text-muted-foreground">Your role in the organisation, and how many people will read new posts and answer requests to join. Only the VOCHE admins read this.</p>
        </div>
        <div className="space-y-2">
          <Label htmlFor="ask-language">Language</Label>
          <LanguageSelect id="ask-language" hint="ask-language-hint" value={form.language} onChange={language => set({ language })} />
          <p id="ask-language-hint" className="text-xs text-muted-foreground">The one most people will write in. The buttons and menus of VOCHE stay in English for now.</p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" className="cursor-pointer gap-2" disabled={ask.isPending || !ready}>
            {ask.isPending && <Loader2 size={16} className="animate-spin" />}
            {waits ? 'Save the changes' : last?.status === 'refused' ? 'Send it again' : 'Send the request'}
          </Button>
          {waits && <Button type="button" variant="outline" className="cursor-pointer" onClick={() => setTakingBack(true)}>Take it back</Button>}
        </div>
      </form>
      <ConfirmDialog
        open={takingBack} title="Take your request back?" text="It is deleted, and nobody decides about it any more. You can ask again later."
        yes="Yes, take it back" no="Keep it" pending={takeBack.isPending} onClose={() => setTakingBack(false)}
        onYes={() => takeBack.mutate(undefined, { onSettled: () => setTakingBack(false) })}
      />
    </Card>
  );
}
