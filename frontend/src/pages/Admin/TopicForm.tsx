import { useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { ArrowLeft, Loader2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { NativeSelect } from '../../components/ui/native-select';
import { Textarea } from '../../components/ui/textarea';
import { useAuthContext } from '../../contexts/AuthContext';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { topicService } from '../../services/topicService';
import type { TopicCard, TopicDetail, TopicValues } from '../../types/blocks';
import { addressFrom, isAddress } from '../../utils/address';
import { DecisionDialog, ToneBadge, type DecisionConfig } from './AdminParts';
import { useWriting } from './useWriting';
import { AddressField, CheckLine, FormCard, Missing, Outdated, WhoItIsFor } from './WritingParts';

const MOST_FACTS = 20;

interface Draft extends Omit<TopicValues, 'key_facts'> {
  /** One on each line */
  facts: string;
  /** The address was typed by hand, or people use it already: a new name leaves it alone */
  ownAddress: boolean;
  version?: string;
}

const factsOf = (text: string) => Array.from(new Set(text.split('\n').map(line => line.trim()).filter(Boolean)));

/** Write a topic, or change one. The text is kept while someone looks at another section. */
export default function TopicForm({ topic, onDone, onMade, onRestart, onNewest }: {
  topic?: TopicDetail;
  onDone: () => void;
  /** A new topic was saved */
  onMade?: (topic: TopicDetail) => void;
  /** Throw the text away and begin with the newest one */
  onRestart?: () => void;
  onNewest?: () => void;
}) {
  const { user } = useAuthContext();
  const { handleError } = useErrorHandler();
  const queryClient = useQueryClient();
  const { draft, written, change, finish } = useWriting<Draft>(`${user?.id} topic ${topic?.id ?? 'new'}`, () => ({
    name: topic?.name ?? '', slug: topic?.slug ?? '', topic_type: topic?.topic_type ?? 'condition', plain_summary: topic?.plain_summary ?? '',
    facts: topic?.key_facts.join('\n') ?? '', is_featured: topic?.is_featured ?? false,
    audience: topic?.audience ?? 'everyone', language: topic?.language ?? 'en', place_codes: topic?.place_codes ?? [],
    ownAddress: !!topic, version: topic?.updated_at,
  }));
  const [asking, setAsking] = useState<{ config: DecisionConfig; then: () => void } | null>(null);
  const outdated = !!topic && draft.version !== topic.updated_at;
  const isPublic = !!topic?.is_published;

  const save = useMutation({
    mutationFn: (is_published: boolean) => {
      const { facts, ownAddress: _, version, ...text } = draft;
      const values = { ...text, name: text.name.trim(), plain_summary: text.plain_summary.trim(), key_facts: factsOf(facts), is_published };
      return topic ? topicService.update(topic.id, { ...values, version }) : topicService.create(values);
    },
    onSuccess: saved => {
      finish();
      for (const lists of ['topics', 'guides']) queryClient.invalidateQueries({ queryKey: [lists] });
      toast.success(saved.is_published ? (isPublic ? 'The topic is up to date' : 'The topic is published')
        : isPublic ? 'The topic is hidden' : 'The topic is saved', { description: saved.is_published ? undefined : 'Only admins see it.' });
      if (topic) onDone(); else onMade?.(saved);
    },
    onError: error => {
      if ((error as { status?: number }).status === 409) onNewest?.();
      handleError(error);
    },
  });

  const facts = factsOf(draft.facts);
  const problems = [
    draft.name.trim().length < 2 && 'Give the topic a name.',
    !draft.slug && 'The topic needs an address.',
    !draft.plain_summary.trim() && 'Write what it is, in a few sentences.',
    facts.length > MOST_FACTS && `There can be ${MOST_FACTS} key facts. Take ${facts.length - MOST_FACTS} out.`,
  ].filter(Boolean) as string[];
  const ready = !problems.length && isAddress(draft.slug) && !outdated && !save.isPending;
  const submit = (publish: boolean) => { if (ready) save.mutate(publish); };
  const leave = () => {
    if (!written) { onDone(); return; }
    setAsking({
      config: { title: 'Leave without saving?', description: 'What you wrote here is thrown away.', confirmLabel: 'Throw it away', destructive: true, reason: 'none' },
      then: () => { finish(); onDone(); },
    });
  };
  const hide = () => setAsking({
    config: { title: 'Hide this topic?', description: 'Only admins see it then. Its trials, guides, events and resources stay on VOCHE, and people who follow it still do when you publish it again.', confirmLabel: 'Hide it', reason: 'none' },
    then: () => submit(false),
  });
  // Enter in a field saves, and never publishes
  const onSubmit = (e: FormEvent) => { e.preventDefault(); submit(isPublic); };

  return (
    <>
      <form onSubmit={onSubmit} className="max-w-3xl space-y-5">
        <div className="space-y-2">
          <Button type="button" variant="ghost" size="sm" className="-ml-3" onClick={leave}><ArrowLeft /> All topics</Button>
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="text-xl font-semibold">{topic ? 'Change a topic' : 'Write a topic'}</h2>
            {topic && <ToneBadge tone={isPublic ? 'green' : 'gray'}>{isPublic ? 'Published' : 'Not public'}</ToneBadge>}
          </div>
        </div>

        {outdated && <Outdated what="topic" newest={`/topics/${topic.slug}`} onRestart={() => { finish(); onRestart?.(); }} />}

        <FormCard title="The topic" text="A topic page collects everything about one condition or theme.">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-[1fr_auto]">
            <div className="space-y-2">
              <Label htmlFor="name">Name</Label>
              <Input
                id="name" value={draft.name} maxLength={150} required placeholder="Hepatitis B" aria-describedby={topic ? undefined : 'name-hint'}
                onChange={e => change({ name: e.target.value, ...(!draft.ownAddress && { slug: addressFrom(e.target.value, 120) }) })}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="type">Kind</Label>
              <NativeSelect id="type" value={draft.topic_type} onChange={e => change({ topic_type: e.target.value as TopicCard['topic_type'] })}>
                <option value="condition">Condition</option>
                <option value="theme">Theme</option>
              </NativeSelect>
            </div>
          </div>
          {!topic && <p id="name-hint" className="-mt-2 text-xs text-muted-foreground">Trials about a condition with exactly this name are added to the topic at once.</p>}
          <AddressField place="topics" value={draft.slug} longest={120} isPublic={isPublic} onChange={slug => change({ slug, ownAddress: true })} />
          <div className="space-y-2">
            <Label htmlFor="summary">What it is</Label>
            <Textarea id="summary" rows={4} maxLength={5000} required value={draft.plain_summary} aria-describedby="summary-hint" onChange={e => change({ plain_summary: e.target.value })} />
            <p id="summary-hint" className="text-xs text-muted-foreground">Two or three short sentences in everyday words.</p>
          </div>
          <div className="space-y-2">
            <Label htmlFor="facts">Key facts <span className="font-normal text-muted-foreground">(optional)</span></Label>
            <Textarea id="facts" rows={4} value={draft.facts} aria-describedby="facts-hint" onChange={e => change({ facts: e.target.value })} />
            <p id="facts-hint" className="text-xs text-muted-foreground">One short fact on each line.</p>
          </div>
          <CheckLine checked={draft.is_featured} onChange={is_featured => change({ is_featured })} hint="Featured topics come first in the list.">Featured</CheckLine>
        </FormCard>

        <WhoItIsFor value={draft} onChange={change} />

        <div className="space-y-3">
          <Missing problems={problems} />
          <div className="flex flex-wrap gap-2">
            {!isPublic && <Button type="button" disabled={!ready} onClick={() => submit(true)}>{save.isPending && <Loader2 className="animate-spin" />} Publish</Button>}
            <Button type="submit" variant={isPublic ? 'default' : 'outline'} disabled={!ready || (!!topic && !written)}>
              {topic ? 'Save the changes' : 'Save as a draft'}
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
