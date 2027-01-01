import { useRef, useState } from 'react';
import { Loader2, Star } from 'lucide-react';
import { Button } from '../ui/button';
import { Checkbox } from '../ui/checkbox';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '../ui/dialog';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Textarea } from '../ui/textarea';
import { useCreateReview } from '../../hooks/useReviews';
import { RATING_LABELS, type RatingKey } from '../../types/blocks';

const MAX_TEXT = 2000;
const KEYS = Object.keys(RATING_LABELS) as RatingKey[];
const FIELD = 'border border-[hsl(var(--border))] bg-[hsl(var(--card))]';

/** Stars as radio buttons: Tab reaches the group, the arrow keys choose. */
function StarInput({ name, label, value, required, onChange }: {
  name: string;
  label: string;
  value: number | undefined;
  required?: boolean;
  onChange: (value: number | undefined) => void;
}) {
  return (
    <fieldset className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
      <legend className="float-start text-sm font-medium">
        {label} <span className="font-normal text-muted-foreground">({required ? 'required' : 'optional'})</span>
      </legend>
      <div className="flex items-center">
        {[1, 2, 3, 4, 5].map(star => (
          <label key={star} className="cursor-pointer">
            <input
              type="radio"
              name={name}
              value={star}
              checked={value === star}
              required={required}
              onChange={() => onChange(star)}
              className="peer sr-only"
            />
            <span className="block rounded p-1 peer-focus-visible:ring-2 peer-focus-visible:ring-[hsl(var(--ring))]">
              <Star
                size={24}
                aria-hidden="true"
                className={value && star <= value ? 'fill-amber-400 text-amber-500' : 'text-muted-foreground'}
              />
            </span>
            <span className="sr-only">{star} out of 5</span>
          </label>
        ))}
        {/* Kept when hidden, so the stars of every row line up */}
        <Button
          type="button"
          variant="ghost"
          size="sm"
          className={value && !required ? '' : 'invisible'}
          aria-label={`Clear ${label} rating`}
          onClick={() => onChange(undefined)}
        >
          Clear
        </Button>
      </div>
    </fieldset>
  );
}

function Confirm({ id, checked, onChange, children }: {
  id: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
  children: React.ReactNode;
}) {
  return (
    <div className="flex items-start gap-3">
      <Checkbox
        id={id}
        checked={checked}
        onCheckedChange={v => onChange(v === true)}
        className="mt-0.5 border-[hsl(var(--foreground))] data-[state=checked]:bg-[hsl(var(--primary))]"
      />
      <Label htmlFor={id} className="text-sm font-normal leading-snug cursor-pointer">{children}</Label>
    </div>
  );
}

function ReviewForm({ trialId, onDone }: { trialId: string; onDone: () => void }) {
  const create = useCreateReview(trialId);
  const [ratings, setRatings] = useState<Partial<Record<RatingKey, number>>>({});
  const [date, setDate] = useState('');
  const [text, setText] = useState('');
  const [anonymous, setAnonymous] = useState(false);
  const [consent, setConsent] = useState(false);
  const [aboutConduct, setAboutConduct] = useState(false);
  // isPending updates a moment late: a double click would otherwise send twice
  const sending = useRef(false);

  // The member's own calendar day, not the UTC one
  const today = new Date().toLocaleDateString('en-CA');
  const ready = !!ratings.overall && !!date && date <= today && consent && aboutConduct;

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!ready || sending.current) return;
    sending.current = true;
    create.mutate({
      communication_rating: ratings.communication,
      burden_rating: ratings.burden,
      travel_rating: ratings.travel,
      support_rating: ratings.support,
      overall_rating: ratings.overall!,
      review_text: text.trim() || undefined,
      participation_date: date,
      is_anonymous_public: anonymous,
      consent: true,
      about_trial_conduct: true,
    }, { onSuccess: onDone, onError: () => { sending.current = false; } });
  };

  return (
    <form onSubmit={submit} className="space-y-5">
      {KEYS.map(key => (
        <StarInput
          key={key}
          name={`rating-${key}`}
          label={RATING_LABELS[key]}
          required={key === 'overall'}
          value={ratings[key]}
          onChange={value => setRatings(previous => ({ ...previous, [key]: value }))}
        />
      ))}

      <div className="space-y-2">
        <Label htmlFor="review-date">When did you take part? (required)</Label>
        <Input
          id="review-date"
          type="date"
          max={today}
          required
          value={date}
          onChange={e => setDate(e.target.value)}
          className={FIELD}
        />
      </div>

      <div className="space-y-2">
        <Label htmlFor="review-text">Your experience (optional)</Label>
        <Textarea
          id="review-text"
          value={text}
          maxLength={MAX_TEXT}
          rows={4}
          onChange={e => setText(e.target.value)}
          className={FIELD}
        />
        <p className="text-xs text-muted-foreground text-end">{text.length}/{MAX_TEXT}</p>
      </div>

      <div className="space-y-3">
        <Confirm id="review-anonymous" checked={anonymous} onChange={setAnonymous}>
          Hide my name on the public review
        </Confirm>
        <Confirm id="review-consent" checked={consent} onChange={setConsent}>
          I agree that VOCHE may publish this review on the trial page (required)
        </Confirm>
        <Confirm id="review-conduct" checked={aboutConduct} onChange={setAboutConduct}>
          My review is about how the trial was run, not whether the treatment worked (required)
        </Confirm>
      </div>

      {create.isError && (
        <p role="alert" className="rounded-lg border border-[hsl(var(--destructive))] p-3 text-sm font-medium">
          {(create.error as { message?: string }).message || 'Could not send your review. Please try again.'}
        </p>
      )}

      {!ready && (
        <p id="review-missing" className="text-xs text-muted-foreground">
          To send, give an overall rating and the date, and tick both required boxes.
        </p>
      )}

      <DialogFooter className="gap-2">
        <Button type="button" variant="outline" className="border-[hsl(var(--border))]" onClick={onDone}>
          Cancel
        </Button>
        <Button type="submit" disabled={!ready || create.isPending} aria-describedby={ready ? undefined : 'review-missing'}>
          {create.isPending && <Loader2 className="animate-spin" />}
          Send review
        </Button>
      </DialogFooter>
    </form>
  );
}

export function ReviewFormModal({ trialId, open, onOpenChange }: {
  trialId: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto border-[hsl(var(--border))] bg-[hsl(var(--card))] text-[hsl(var(--card-foreground))]">
        <DialogHeader>
          <DialogTitle>Share your experience</DialogTitle>
          <DialogDescription className="text-[hsl(var(--foreground))]">
            Reviews are about how the trial was run: communication, time and travel, and support. Please don't
            describe whether the treatment worked.
          </DialogDescription>
        </DialogHeader>
        {/* Mounted only while open, so each opening starts empty */}
        <ReviewForm trialId={trialId} onDone={() => onOpenChange(false)} />
      </DialogContent>
    </Dialog>
  );
}
