import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { CheckCircle2, Loader2, Plus, UsersRound, XCircle } from 'lucide-react';
import { LanguageSelect } from '../../components/community/LanguageSelect';
import { SpaceAccessFields } from '../../components/community/SpaceAccessFields';
import { VISIBILITIES } from '../../components/community/spaceInfo';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '../../components/ui/dialog';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { NativeSelect } from '../../components/ui/native-select';
import { Textarea } from '../../components/ui/textarea';
import {
  useCommunityHosting, useDecideCommunityRequest, useOpenCommunityAgain, useSetHosting, useStartCommunity,
} from '../../hooks/useCommunityHosting';
import type { HostedCommunity, Hosting, NewCommunity, WaitingCommunityRequest } from '../../services/communityHostingService';
import { count } from '../../utils/count';
import { languageName } from '../../utils/places';
import { DecisionDialog, EmptyState, LoadingCards, ToneBadge, type DecisionConfig } from './AdminParts';
import { timeAgo } from './adminUtils';

const HOSTING: Record<Hosting, string> = {
  own: "VOCHE's own community", member: 'IDA member: free', fee: 'Not a member: yearly fee to agree',
};
const MEMBERSHIP: Record<WaitingCommunityRequest['membership'], string> = {
  yes: 'Yes, they say', no: 'No', unsure: "They don't know",
};

function HostingSelect({ id, value, onChange, disabled, label }: {
  id: string; value: Hosting | ''; onChange: (hosting: Hosting) => void; disabled?: boolean; label?: string;
}) {
  return (
    <NativeSelect id={id} value={value} required disabled={disabled} aria-label={label} onChange={e => e.target.value && onChange(e.target.value as Hosting)}>
      {!value && <option value="">Choose one</option>}
      {(Object.keys(HOSTING) as Hosting[]).map(key => <option key={key} value={key}>{HOSTING[key]}</option>)}
    </NativeSelect>
  );
}

/** Only for the VOCHE admins: who asks for a community, and all communities that aren't inside another one. */
export default function CommunitiesPanel() {
  const { data, isLoading } = useCommunityHosting();
  const [accepting, setAccepting] = useState<WaitingCommunityRequest | null>(null);
  const [refusing, setRefusing] = useState<{ request: WaitingCommunityRequest; config: DecisionConfig } | null>(null);
  const [starting, setStarting] = useState(false);
  const decide = useDecideCommunityRequest();

  if (isLoading) return <LoadingCards />;
  if (!data) return <p role="alert" className="text-sm text-muted-foreground">The communities could not be loaded. Please try again.</p>;

  const refuse = (request: WaitingCommunityRequest) => setRefusing({
    request,
    config: {
      title: `Refuse "${request.name}"?`, description: `${request.display_name} reads your reason, and can change the request and send it again.`,
      confirmLabel: 'Refuse', destructive: true, reason: 'required',
    },
  });

  return (
    <div className="space-y-8">
      <section aria-labelledby="requests-title" className="space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 max-w-2xl">
            <h2 id="requests-title" className="text-lg font-semibold">Who asks for a community</h2>
            <p className="text-sm text-muted-foreground">Check that the person can speak for the organisation. The Steering Committee approves new partner communities, so ask it before you say yes.</p>
          </div>
          <Button className="cursor-pointer gap-2" onClick={() => setStarting(true)}><Plus size={18} />Start a community</Button>
        </div>
        {data.waiting.length === 0 ? (
          <EmptyState icon={<UsersRound size={28} />} title="No requests are waiting" text="Organisations that want their own community appear here." />
        ) : (
          <ul className="space-y-4">
            {data.waiting.map(request => (
              <li key={request.id}>
                <Card className="space-y-4 p-5">
                  <div>
                    <h3 className="break-words font-semibold">{request.name}</h3>
                    <p className="break-words text-sm text-muted-foreground">{request.organisation}</p>
                  </div>
                  <dl className="grid grid-cols-1 gap-x-6 gap-y-3 text-sm sm:grid-cols-[auto_1fr] [&_dd]:min-w-0 [&_dd]:whitespace-pre-wrap [&_dd]:break-words [&_dt]:text-muted-foreground">
                    <dt>What it is for</dt><dd>{request.purpose}</dd>
                    <dt>Who will run it</dt><dd>{request.run_by}</dd>
                    <dt>Member of IDA</dt><dd>{MEMBERSHIP[request.membership]}</dd>
                    <dt>Language</dt><dd>{languageName(request.language)}</dd>
                    {request.link && <><dt>Website</dt><dd><a href={request.link} target="_blank" rel="noopener noreferrer nofollow" className="break-all text-primary-color underline">{request.link}</a></dd></>}
                  </dl>
                  <p className="break-words text-xs text-muted-foreground">
                    Sent {timeAgo(request.submitted_at)} by {request.display_name} · {request.email}
                    {request.refused_before > 0 && ` · Refused ${count(request.refused_before, 'time')} before`}
                  </p>
                  <div className="flex flex-wrap gap-2">
                    <Button size="sm" className="cursor-pointer gap-1.5" aria-label={`Approve ${request.name}`} onClick={() => setAccepting(request)}><CheckCircle2 size={16} /> Approve</Button>
                    <Button size="sm" variant="outline" className="cursor-pointer gap-1.5" aria-label={`Refuse ${request.name}`} onClick={() => refuse(request)}><XCircle size={16} /> Refuse</Button>
                  </div>
                </Card>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="communities-title" className="space-y-4">
        <div>
          <h2 id="communities-title" className="text-lg font-semibold">All communities</h2>
          <p className="text-sm text-muted-foreground">
            What you choose under "Hosting" is only a note for the admins: VOCHE takes no payments. To rename or close a community, open it and go to Manage.
          </p>
        </div>
        <Card className="p-0">
          <ul className="divide-y divide-border">{data.communities.map(community => <CommunityRow key={community.slug} community={community} />)}</ul>
        </Card>
      </section>

      {accepting && <AcceptDialog request={accepting} onClose={() => setAccepting(null)} />}
      {starting && <StartDialog onClose={() => setStarting(false)} />}
      <DecisionDialog
        config={refusing?.config ?? null} pending={decide.isPending} onCancel={() => setRefusing(null)}
        onConfirm={({ reason }) => refusing && decide.mutate(
          { request: refusing.request, decision: { approve: false, reason, submitted_at: refusing.request.submitted_at } },
          { onSettled: () => setRefusing(null) },
        )}
      />
    </div>
  );
}

function CommunityRow({ community }: { community: HostedCommunity }) {
  const setHosting = useSetHosting();
  const openAgain = useOpenCommunityAgain();
  return (
    <li className="flex flex-wrap items-center gap-x-6 gap-y-3 p-4">
      <div className="min-w-[min(220px,100%)] flex-1">
        <h3 className="flex flex-wrap items-center gap-2 break-words font-medium">
          {community.is_open ? <Link to={`/community/${community.slug}`} className="hover:underline">{community.name}</Link> : community.name}
          {!community.is_open && <ToneBadge tone="gray">Closed</ToneBadge>}
        </h3>
        <p className="break-words text-xs text-muted-foreground">
          {VISIBILITIES[community.visibility].label} · {count(community.member_count, 'member')} · {community.owners.length ? `Owner: ${community.owners.join(', ')}` : 'No owner yet'}
        </p>
      </div>
      {!community.is_open && (
        <Button size="sm" variant="outline" className="cursor-pointer" aria-label={`Open ${community.name} again`} disabled={openAgain.isPending} onClick={() => openAgain.mutate(community)}>Open again</Button>
      )}
      <div className="w-full sm:w-72">
        <HostingSelect
          id={`hosting-${community.slug}`} label={`Hosting of ${community.name}`} disabled={setHosting.isPending}
          value={setHosting.isPending ? setHosting.variables.hosting : community.hosting} onChange={hosting => setHosting.mutate({ community, hosting })}
        />
      </div>
    </li>
  );
}

/** A yes: the name can still change, and what was agreed about the hosting is written down. */
function AcceptDialog({ request, onClose }: { request: WaitingCommunityRequest; onClose: () => void }) {
  const [name, setName] = useState(request.name);
  const [hosting, setHosting] = useState<Hosting | ''>(request.membership === 'yes' ? 'member' : request.membership === 'no' ? 'fee' : '');
  const decide = useDecideCommunityRequest();
  const ready = name.trim().length >= 3 && !!hosting;

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (decide.isPending || !name.trim() || !hosting) return;
    // After "this name is taken" the dialog stays open, to choose another one
    decide.mutate({ request, decision: { approve: true, name: name.trim(), hosting, submitted_at: request.submitted_at } }, {
      onSuccess: onClose,
      onError: error => { if ((error as { code?: string }).code !== 'NAME_TAKEN') onClose(); },
    });
  };

  return (
    <Dialog open onOpenChange={next => { if (!next && !decide.isPending) onClose(); }}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-[520px]">
        <DialogHeader>
          <DialogTitle>Make this community?</DialogTitle>
          <DialogDescription>
            It gets its own page at once, and {request.display_name} becomes its owner and is told. Everyone sees that it exists, only its members read it,
            and people ask to join. The owner can change that.
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="space-y-5">
          <div className="space-y-2">
            <Label htmlFor="accept-name">Name</Label>
            <Input id="accept-name" required minLength={3} maxLength={100} value={name} onChange={e => setName(e.target.value)} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="accept-hosting">Hosting</Label>
            <HostingSelect id="accept-hosting" value={hosting} onChange={setHosting} />
            <p className="text-xs text-muted-foreground">Only a note for the admins. Agree on a fee outside VOCHE.</p>
          </div>
          <DialogFooter className="gap-2">
            <Button type="button" variant="outline" className="cursor-pointer" onClick={onClose} disabled={decide.isPending}>Cancel</Button>
            <Button type="submit" className="cursor-pointer gap-2" disabled={decide.isPending || !ready}>
              {decide.isPending && <Loader2 size={16} className="animate-spin" />}Yes, make it
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

const EMPTY: NewCommunity = { name: '', description: '', visibility: 'listed', joining: 'request', language: 'en', hosting: 'own' };

/** Without a request, for example for Global Health. */
function StartDialog({ onClose }: { onClose: () => void }) {
  const [form, setForm] = useState(EMPTY);
  const navigate = useNavigate();
  const start = useStartCommunity();
  const set = (change: Partial<NewCommunity>) => setForm(old => ({ ...old, ...change }));
  const ready = form.name.trim().length >= 3 && !!form.description.trim();

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (start.isPending || !ready) return;
    try {
      const { slug } = await start.mutateAsync(form);
      navigate(`/community/${slug}?tab=manage`);
    } catch { /* the hook says what went wrong, and the form stays as it is */ }
  };

  return (
    <Dialog open onOpenChange={next => { if (!next && !start.isPending) onClose(); }}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-[560px]">
        <DialogHeader>
          <DialogTitle>Start a community</DialogTitle>
          <DialogDescription>It gets its own page, members, discussions, events and resources. You become its owner. Later you can choose another owner and leave.</DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="space-y-5">
          <div className="space-y-2">
            <Label htmlFor="start-name">Name</Label>
            <Input id="start-name" required minLength={3} maxLength={100} value={form.name} onChange={e => set({ name: e.target.value })} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="start-description">What it is for</Label>
            <Textarea id="start-description" required maxLength={1000} className="min-h-[80px]" value={form.description} onChange={e => set({ description: e.target.value })} />
          </div>
          <SpaceAccessFields id="start" visibility={form.visibility} joining={form.joining} onChange={set} />
          <div className="space-y-2">
            <Label htmlFor="start-language">Language</Label>
            <LanguageSelect id="start-language" value={form.language} onChange={language => set({ language })} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="start-hosting">Hosting (only a note for the admins)</Label>
            <HostingSelect id="start-hosting" value={form.hosting} onChange={hosting => set({ hosting })} />
          </div>
          <DialogFooter className="gap-2">
            <Button type="button" variant="outline" className="cursor-pointer" onClick={onClose} disabled={start.isPending}>Cancel</Button>
            <Button type="submit" className="cursor-pointer gap-2" disabled={start.isPending || !ready}>
              {start.isPending && <Loader2 size={16} className="animate-spin" />}Start the community
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
