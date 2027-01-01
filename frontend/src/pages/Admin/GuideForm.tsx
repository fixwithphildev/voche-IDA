import { useRef, useState, type FormEvent } from 'react';
import { flushSync } from 'react-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { ArrowLeft, Bold, Heading2, Link as LinkIcon, List, Loader2, Search } from 'lucide-react';
import { GuideText } from '../../components/blocks/GuideText';
import { Button } from '../../components/ui/button';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { Textarea } from '../../components/ui/textarea';
import { useAuthContext } from '../../contexts/AuthContext';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { useAllTopics } from '../../hooks/useTopics';
import { guideService } from '../../services/guideService';
import type { GuideDetail, GuideStatus, GuideValues, Reviewer } from '../../types/blocks';
import { addressFrom, isAddress } from '../../utils/address';
import { count } from '../../utils/count';
import { DecisionDialog, ToneBadge, type DecisionConfig } from './AdminParts';
import { GUIDE_STATUS } from './adminUtils';
import { useSearch, useWriting } from './useWriting';
import { AddressField, CheckLine, Chosen, FormCard, Missing, Outdated, Switcher, WhoItIsFor } from './WritingParts';

const MOST_TOPICS = 10;
const MOST_REVIEWERS = 20;
const LONGEST = 100_000;

interface Draft extends Omit<GuideValues, 'reviewer_ids'> {
  reviewers: Reviewer[];
  /** The address was typed by hand, or people use it already: a new title leaves it alone */
  ownAddress: boolean;
  checkedAgain: boolean;
  version?: string;
}

/** Write a guide, or change one. The text is kept while someone looks at another section. */
export default function GuideForm({ guide, onDone, onRestart, onNewest }: {
  guide?: GuideDetail;
  onDone: () => void;
  /** Throw the text away and begin with the newest one */
  onRestart?: () => void;
  onNewest?: () => void;
}) {
  const { user } = useAuthContext();
  const { handleError } = useErrorHandler();
  const queryClient = useQueryClient();
  const { draft, written, change, finish } = useWriting<Draft>(`${user?.id} guide ${guide?.id ?? 'new'}`, () => ({
    title: guide?.title ?? '', slug: guide?.slug ?? '', body_markdown: guide?.body_markdown ?? '',
    audience: guide?.audience ?? 'patient', language: guide?.language ?? 'en', place_codes: guide?.place_codes ?? [], topic_ids: guide?.topic_ids ?? [],
    is_universal_trial_guide: guide?.is_universal_trial_guide ?? false, patient_coauthored: guide?.patient_coauthored ?? false,
    reviewers: guide?.reviewers ?? [], ownAddress: !!guide, checkedAgain: false, version: guide?.updated_at,
  }));
  const [asking, setAsking] = useState<{ config: DecisionConfig; then: () => void } | null>(null);
  const outdated = !!guide && draft.version !== guide.updated_at;
  const isPublic = guide?.status === 'published';

  const save = useMutation({
    mutationFn: (status: GuideStatus) => {
      const { reviewers, ownAddress: _, checkedAgain, version, ...text } = draft;
      const values: GuideValues & { status: GuideStatus } = { ...text, title: text.title.trim(), reviewer_ids: reviewers.map(r => r.id), status };
      return guide ? guideService.update(guide.id, { ...values, mark_reviewed: checkedAgain, version }) : guideService.create(values);
    },
    onSuccess: saved => {
      finish();
      for (const lists of ['guides', 'topics']) queryClient.invalidateQueries({ queryKey: [lists] });
      toast.success(saved.status === 'published' ? (isPublic ? 'The guide is up to date' : 'The guide is published')
        : saved.status === 'draft' ? 'The draft is saved' : 'The guide is hidden', { description: saved.status === 'published' ? undefined : 'Only admins see it.' });
      onDone();
    },
    onError: error => {
      if ((error as { status?: number }).status === 409) onNewest?.();
      handleError(error);
    },
  });

  const problems = [
    !draft.title.trim() && 'Give the guide a title.',
    draft.slug.length < 3 && 'The address needs at least 3 letters.',
    !draft.body_markdown.trim() && 'Write the text.',
    draft.body_markdown.includes('](https://)') && 'A link in the text has no address yet. Write it after https://.',
  ].filter(Boolean) as string[];
  const ready = !problems.length && isAddress(draft.slug) && !outdated && !save.isPending;
  const submit = (status: GuideStatus) => { if (ready) save.mutate(status); };
  const leave = () => {
    if (!written) { onDone(); return; }
    setAsking({
      config: { title: 'Leave without saving?', description: 'What you wrote here is thrown away.', confirmLabel: 'Throw it away', destructive: true, reason: 'none' },
      then: () => { finish(); onDone(); },
    });
  };
  const hide = () => setAsking({
    config: { title: 'Hide this guide?', description: 'Only admins see it then. It leaves the lists, the topics, the trials and the search. You can publish it again later.', confirmLabel: 'Hide it', reason: 'none' },
    then: () => submit('archived'),
  });
  // Enter in a field saves, and never publishes
  const onSubmit = (e: FormEvent) => { e.preventDefault(); submit(guide?.status ?? 'draft'); };

  return (
    <>
      <form onSubmit={onSubmit} className="max-w-3xl space-y-5">
        <div className="space-y-2">
          <Button type="button" variant="ghost" size="sm" className="-ml-3" onClick={leave}><ArrowLeft /> All guides</Button>
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="text-xl font-semibold">{guide ? 'Change a guide' : 'Write a guide'}</h2>
            {guide && <ToneBadge tone={GUIDE_STATUS[guide.status].tone}>{GUIDE_STATUS[guide.status].label}</ToneBadge>}
          </div>
        </div>

        {outdated && <Outdated what="guide" newest={`/guides/${guide.slug}`} onRestart={() => { finish(); onRestart?.(); }} />}

        <FormCard title="The guide" text="Use short sentences and everyday words. Say what people can ask their health worker.">
          <div className="space-y-2">
            <Label htmlFor="title">Title</Label>
            <Input
              id="title" value={draft.title} maxLength={255} required placeholder="What is a placebo?"
              onChange={e => change({ title: e.target.value, ...(!draft.ownAddress && { slug: addressFrom(e.target.value, 150) }) })}
            />
          </div>
          <AddressField place="guides" value={draft.slug} longest={150} isPublic={isPublic} onChange={slug => change({ slug, ownAddress: true })} />
          <TextBox value={draft.body_markdown} onChange={body_markdown => change({ body_markdown })} />
        </FormCard>

        <WhoItIsFor value={draft} onChange={change}>
          <PickTopics chosen={draft.topic_ids} onChange={topic_ids => change({ topic_ids })} />
        </WhoItIsFor>

        <FormCard title="Who stands behind it">
          <PickReviewers chosen={draft.reviewers} onChange={reviewers => change({ reviewers })} />
          <CheckLine checked={draft.patient_coauthored} onChange={patient_coauthored => change({ patient_coauthored })} hint="The page says “Written with patients”. Tick it only if they really helped to write it.">
            Patients helped to write it
          </CheckLine>
          {guide?.last_reviewed_at && (
            <CheckLine checked={draft.checkedAgain} onChange={checkedAgain => change({ checkedAgain })} hint="The page then shows today's date.">
              The whole guide was read and checked again today
            </CheckLine>
          )}
        </FormCard>

        <FormCard title="Where it is shown" text="Every published guide is in the list of guides and on the pages of its topics.">
          <CheckLine checked={draft.is_universal_trial_guide} onChange={is_universal_trial_guide => change({ is_universal_trial_guide })} hint="For what everyone should know before they join a trial, as what a placebo is.">
            Also show it on the page of every trial
          </CheckLine>
        </FormCard>

        <div className="space-y-3">
          <Missing problems={problems} />
          <div className="flex flex-wrap gap-2">
            {guide?.status !== 'published' && (
              <Button type="button" disabled={!ready} onClick={() => submit('published')}>{save.isPending && <Loader2 className="animate-spin" />} Publish</Button>
            )}
            <Button type="submit" variant={isPublic ? 'default' : 'outline'} disabled={!ready || (!!guide && !written)}>
              {guide ? 'Save the changes' : 'Save as a draft'}
            </Button>
            {isPublic && <Button type="button" variant="outline" disabled={!ready} onClick={hide}>Hide it</Button>}
            <Button type="button" variant="ghost" onClick={leave}>Cancel</Button>
          </div>
          {!isPublic && <p className="text-sm text-muted-foreground">Ask a health worker to read it before you publish: people decide about their health with it.</p>}
        </div>
      </form>
      {/* Not inside the form: its button would send the form as well */}
      <DecisionDialog config={asking?.config ?? null} pending={false} onCancel={() => setAsking(null)} onConfirm={() => { setAsking(null); asking?.then(); }} />
    </>
  );
}

/** The text with a few buttons for the layout, and how it will look. */
function TextBox({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const [preview, setPreview] = useState(false);
  const box = useRef<HTMLTextAreaElement>(null);
  const words = value.trim() ? value.trim().split(/\s+/).length : 0;

  /** Bold and links go around what is selected. Headings and lists are for whole lines, and a second click takes them away. */
  const put = (kind: 'heading' | 'bold' | 'list' | 'link') => {
    const area = box.current;
    if (!area) return;
    let { selectionStart: from, selectionEnd: to } = area;
    let text: string;
    if (kind === 'bold' || kind === 'link') {
      const chosen = value.slice(from, to);
      text = kind === 'bold' ? `**${chosen || 'bold words'}**` : `[${chosen || 'words to click'}](https://)`;
    } else {
      const mark = kind === 'heading' ? '## ' : '- ';
      from = value.lastIndexOf('\n', from - 1) + 1;
      const end = value.indexOf('\n', to);
      to = end < 0 ? value.length : end;
      const lines = (value.slice(from, to) || (kind === 'heading' ? 'Heading' : 'First point')).split('\n');
      const marked = lines.every(line => line.startsWith(mark));
      text = lines.map(line => (marked ? line.slice(mark.length) : line.startsWith(mark) || !line.trim() ? line : mark + line)).join('\n');
    }
    // The new text has to be in the box before it can be selected
    flushSync(() => onChange(value.slice(0, from) + text + value.slice(to)));
    area.focus();
    area.setSelectionRange(from, from + text.length);
  };
  const TOOLS = [
    { kind: 'heading', label: 'Heading', icon: Heading2 }, { kind: 'bold', label: 'Bold', icon: Bold },
    { kind: 'list', label: 'List', icon: List }, { kind: 'link', label: 'Link', icon: LinkIcon },
  ] as const;

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <Label htmlFor="text">Text</Label>
        <Switcher
          label="Write or look at it" value={preview ? 'look' : 'write'} onChange={id => setPreview(id === 'look')}
          options={[{ id: 'write', label: 'Write' }, { id: 'look', label: 'Look at it' }]}
        />
      </div>
      {preview ? (
        <div className="min-h-40 space-y-4 break-words rounded-lg border border-border p-5 leading-relaxed">
          {value.trim() ? <GuideText>{value}</GuideText> : <p className="text-sm text-muted-foreground">There is no text yet.</p>}
        </div>
      ) : (
        <>
          <div className="flex flex-wrap gap-1" role="group" aria-label="Layout">
            {TOOLS.map(({ kind, label, icon: Icon }) => <Button key={kind} type="button" size="sm" variant="outline" onClick={() => put(kind)}><Icon /> {label}</Button>)}
          </div>
          <Textarea ref={box} id="text" rows={18} value={value} maxLength={LONGEST} required aria-describedby="text-hint" className="leading-relaxed" onChange={e => onChange(e.target.value)} />
        </>
      )}
      <p id="text-hint" className="text-xs text-muted-foreground">
        {words > 0 && `${count(words, 'word')}, about ${count(Math.max(1, Math.round(words / 200)), 'minute')} to read. `}
        Leave an empty line between two paragraphs.
      </p>
    </div>
  );
}

function PickTopics({ chosen, onChange }: { chosen: string[]; onChange: (ids: string[]) => void }) {
  const { data, isError } = useAllTopics();
  return (
    <fieldset className="space-y-2">
      <legend className="text-sm font-medium">Topics</legend>
      {data ? (
        <div className="grid grid-cols-1 gap-x-4 gap-y-2.5 sm:grid-cols-2">
          {data.map(topic => (
            <label key={topic.id} className="flex cursor-pointer items-start gap-3 text-sm">
              <input
                type="checkbox" className="mt-0.5 h-4 w-4 shrink-0 cursor-pointer accent-primary-color" checked={chosen.includes(topic.id)}
                disabled={!chosen.includes(topic.id) && chosen.length >= MOST_TOPICS}
                onChange={e => onChange(e.target.checked ? [...chosen, topic.id] : chosen.filter(id => id !== topic.id))}
              />
              <span className="min-w-0 break-words">{topic.name}{!topic.is_published && <span className="text-muted-foreground"> (not public)</span>}</span>
            </label>
          ))}
        </div>
      ) : <p className="text-sm text-muted-foreground">{isError ? 'The topics could not be loaded.' : 'Loading the topics…'}</p>}
      {data?.length === 0 && <p className="text-sm text-muted-foreground">There are no topics yet.</p>}
    </fieldset>
  );
}

function PickReviewers({ chosen, onChange }: { chosen: Reviewer[]; onChange: (reviewers: Reviewer[]) => void }) {
  const [typed, setTyped] = useState('');
  const search = useSearch(typed);
  const found = useQuery({ queryKey: ['guides', 'reviewers', search], queryFn: () => guideService.reviewers(search), enabled: !!search });
  const choices = (found.data ?? []).filter(r => !chosen.some(c => c.id === r.id));
  return (
    <div className="space-y-2">
      <Label htmlFor="reviewers">Health workers who reviewed it</Label>
      <div className="relative">
        <Search className="absolute left-3 top-3.5 h-4 w-4 text-muted-foreground" aria-hidden="true" />
        <Input
          id="reviewers" type="search" value={typed} maxLength={100} disabled={chosen.length >= MOST_REVIEWERS} className="pl-10" placeholder="Search by name" autoComplete="off" aria-describedby="reviewers-hint"
          onChange={e => setTyped(e.target.value)} onKeyDown={e => { if (e.key === 'Enter') e.preventDefault(); }}
        />
      </div>
      {search && (
        <div aria-live="polite">
          {choices.length > 0 ? (
            <ul className="divide-y divide-border rounded-lg border border-border">
              {choices.map(person => (
                <li key={person.id} className="flex items-center justify-between gap-3 px-3 py-2 text-sm">
                  <span className="min-w-0 break-words">{person.name}, {person.role_title}</span>
                  <Button type="button" size="sm" variant="outline" aria-label={`Add ${person.name}`} onClick={() => { onChange([...chosen, person]); setTyped(''); }}>Add</Button>
                </li>
              ))}
            </ul>
          ) : <p className="text-sm text-muted-foreground">{found.isError ? 'The search did not work. Please try again.' : found.data ? 'No other verified health worker has this name.' : 'Searching…'}</p>}
        </div>
      )}
      <Chosen label="Reviewers" items={chosen.map(r => ({ id: r.id, name: `${r.name}, ${r.role_title}` }))} onRemove={id => onChange(chosen.filter(r => r.id !== id))} />
      <p id="reviewers-hint" className="text-xs text-muted-foreground">
        Only verified health workers can be named. Their name is shown under the guide, so ask them first. VOCHE tells them when it is public.
      </p>
    </div>
  );
}
