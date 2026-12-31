import type { ClinicalTrial } from '../types/db';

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
