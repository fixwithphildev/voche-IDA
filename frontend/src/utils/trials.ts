import type { ClinicalTrial } from '../types/db';
import type { TrustLabel } from '../types/blocks';

/** "Kenya, Uganda, Zambia and 4 more": a large trial runs in dozens of countries. */
export function countriesOf(trial: Pick<ClinicalTrial, 'countries'>, atMost = 3): string {
  const countries = trial.countries ?? [];
  const more = countries.length - atMost;
  return countries.slice(0, atMost).join(', ') + (more > 0 ? ` and ${more} more` : '');
}

/** Where an imported trial comes from, with the page about it there. Undefined for a trial VOCHE added itself. */
export function sourceOf(trial: ClinicalTrial): { name: string; url?: string } | undefined {
  if (!trial.sync_source || trial.sync_source === 'manual') return undefined;
  return { name: trial.metadata?.source_name ?? 'the trial register', url: trial.metadata?.source_url };
}

/** "Automated feed" is what the database gives every new trial. It is only true for one that came from a register. */
export function trustLabelOf(trial: ClinicalTrial): TrustLabel | null {
  return trial.trust_label === 'automated_feed' && !sourceOf(trial) ? null : trial.trust_label ?? null;
}
