import type { ReactNode } from 'react';
import { ExternalLink, HelpCircle, MapPin } from 'lucide-react';
import { Badge } from '../../../components/ui/badge';
import { Button } from '../../../components/ui/button';
import { Card } from '../../../components/ui/card';
import { LongText } from '../../../components/ui/LongText';
import { formatDay } from '../../../utils/date';
import { sourceOf } from '../../../utils/trials';
import type { TrialPage } from '../../../types/db';
import { Layer, PANEL } from './Layer';

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs font-bold text-muted-foreground uppercase tracking-wider mb-1">{label}</dt>
      <dd className="font-medium">{children}</dd>
    </div>
  );
}

function Explained({ title, text }: { title: string; text: string | null }) {
  return (
    <div className="space-y-1">
      <h3 className="font-bold">{title}</h3>
      <p className={`leading-relaxed whitespace-pre-line ${text ? '' : 'text-muted-foreground'}`}>
        {text || 'Not added yet. Ask the trial team when you contact them.'}
      </p>
    </div>
  );
}

const MANY_SITES = 6;

/** "Nairobi, Kisumu and 3 more": a large trial has dozens of sites in one country. */
function citiesIn(country: string, sites: TrialPage['sites']): string {
  const cities = [...new Set(sites.filter(site => site.country === country).map(site => site.city))];
  return cities.slice(0, 8).join(', ') + (cities.length > 8 ? ` and ${cities.length - 8} more` : '');
}

function Places({ trial: { sites, countries } }: { trial: TrialPage }) {
  const pin = <MapPin size={18} className="mt-0.5 shrink-0 text-primary-color" aria-hidden="true" />;
  if (sites.length > 0 && sites.length <= MANY_SITES) {
    return (
      <ul className="space-y-2">
        {sites.map(site => (
          <li key={`${site.site_name}-${site.city}`} className="flex items-start gap-2">
            {pin}
            <span className="min-w-0 break-words">
              <span className="font-medium">{site.site_name}</span>, {site.city}, {site.country}
              {!site.is_recruiting && <span className="text-muted-foreground"> (not recruiting)</span>}
            </span>
          </li>
        ))}
      </ul>
    );
  }
  return (
    <ul className="space-y-2">
      {(countries?.length ? countries : ['Not specified']).map(country => {
        const cities = citiesIn(country, sites);
        return (
          <li key={country} className="flex items-start gap-2">
            {pin}
            <span className="min-w-0 break-words"><span className="font-medium">{country}</span>{cities && `: ${cities}`}</span>
          </li>
        );
      })}
    </ul>
  );
}

/** Layer 1: what the trial is, where and what it asks of you, and how to reach the team. */
export function ForYouLayer({ trial, actions }: { trial: TrialPage; actions: ReactNode }) {
  const enrolled = trial.enrollment_count ?? trial.enrollment ?? 0;
  const summary = trial.plain_summary || trial.summary;
  const source = sourceOf(trial);
  const imported = trial.on_voche === false;
  const sample = trial.metadata?.sample === true; // invented, so its number would open the page of another study
  return (
    <Layer id="for-me" title="Is this trial for me?" icon={HelpCircle}>
      <Card className={`p-6 md:p-8 space-y-6 ${PANEL}`}>
        <div className="space-y-3">
          <Badge className="bg-[hsl(var(--muted))] text-[hsl(var(--foreground))] border-[hsl(var(--border))]">
            {trial.status}
          </Badge>
          <LongText text={summary || 'No summary has been added for this trial yet.'} about="the summary" className="text-lg" />
        </div>

        <div className="space-y-3">
          <div className="flex flex-col sm:flex-row sm:flex-wrap gap-3">
            {!sample && (
              <Button asChild size="lg" className="scroll-mb-28">
                <a href={trial.contact_url} target="_blank" rel="noopener noreferrer">
                  Contact the trial team <ExternalLink aria-hidden="true" />
                  <span className="sr-only">(opens in a new tab)</span>
                </a>
              </Button>
            )}
            {actions}
          </div>
          {sample ? (
            <p className="text-sm text-muted-foreground">This is a sample, so there is no trial team to contact.</p>
          ) : trial.contact ? (
            <p className="text-sm text-muted-foreground break-words">Primary contact: {trial.contact}</p>
          ) : imported && source && (
            <p className="text-sm text-muted-foreground">The names and phone numbers are on {source.name}.</p>
          )}
        </div>

        <div className="space-y-2 border-t border-[hsl(var(--border))] pt-6">
          <h3 className="font-bold">Locations</h3>
          <Places trial={trial} />
        </div>

        <Explained title="Visits and time" text={trial.visits_and_time} />
        <Explained title="Costs and compensation" text={trial.costs_and_compensation} />

        {trial.eligibility_criteria && (
          <div className="space-y-1">
            <h3 className="font-bold">Who can join</h3>
            <LongText text={trial.eligibility_criteria} about="who can join" />
          </div>
        )}

        <dl className="grid sm:grid-cols-2 gap-4 border-t border-[hsl(var(--border))] pt-6">
          <Fact label="Sponsor">{trial.sponsor || 'Not specified'}</Fact>
          <Fact label="Condition and phase">{trial.disease_area}, {trial.phase}</Fact>
          <Fact label="Start date">{trial.start_date ? formatDay(trial.start_date) : 'To be decided'}</Fact>
          <Fact label="Expected end">
            {trial.estimated_completion ? formatDay(trial.estimated_completion) : 'To be decided'}
          </Fact>
          {/* The register an imported trial comes from doesn't say how many people joined */}
          {source
            ? !!trial.max_enrollment && <Fact label="Looking for">{trial.max_enrollment.toLocaleString('en')} people in total</Fact>
            : <Fact label="Places filled">{enrolled} of {trial.max_enrollment || '?'} participants</Fact>}
        </dl>

        {source && (
          <p className="text-sm text-muted-foreground">
            Source: {source.url ? <a href={source.url} target="_blank" rel="noopener noreferrer" className="text-primary-color underline">{source.name}</a> : source.name}
            {trial.nct_id && `, study ${trial.nct_id}`}
            {trial.last_synced_at && `, last checked on ${formatDay(trial.last_synced_at)}`}.
            {' '}VOCHE does not run or check this trial.
          </p>
        )}
      </Card>
    </Layer>
  );
}
