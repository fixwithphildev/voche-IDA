import type { ReactNode } from 'react';
import { Briefcase, Building2, ExternalLink, Languages, MapPin } from 'lucide-react';
import { CompanyGateNotice } from '../blocks/CompanyGateNotice';
import { TrustBadge } from '../blocks/TrustBadge';
import { Avatar, AvatarFallback, AvatarImage } from '../ui/avatar';
import { Badge } from '../ui/badge';
import type { DirectoryPerson } from '../../types/directory';
import { pictureUrl } from '../../utils/pictureUrl';
import { countryName, languageName } from '../../utils/places';
import { userTypeLabel } from '../../utils/userTypes';

const initials = (name: string) => name.split(/\s+/).filter(Boolean).map(part => part[0]).join('').slice(0, 2).toUpperCase();

export function PersonPicture({ person }: { person: Pick<DirectoryPerson, 'avatar' | 'display_name'> }) {
  return (
    <Avatar className="h-12 w-12">
      <AvatarImage src={pictureUrl(person.avatar)} />
      <AvatarFallback className="bg-primary-muted text-sm font-bold text-primary">{initials(person.display_name)}</AvatarFallback>
    </Avatar>
  );
}

function Line({ icon: Icon, label, children }: { icon: typeof MapPin; label: string; children: ReactNode }) {
  return (
    <li className="flex items-start gap-2">
      <Icon size={15} className="mt-0.5 shrink-0 text-muted-foreground" aria-hidden="true" />
      <span className="min-w-0 break-words"><span className="sr-only">{label}: </span>{children}</span>
    </li>
  );
}

/** The facts about someone, one on each line. */
export function PersonFacts({ person, short = false }: { person: DirectoryPerson; short?: boolean }) {
  const names = person.organisations.map(organisation => organisation.name);
  return (
    <ul className="space-y-1 text-sm">
      {person.role_title && <Line icon={Briefcase} label="Role">{person.role_title}</Line>}
      {names.length > 0 && (
        <Line icon={Building2} label="Organisations">
          {short && names.length > 2 ? `${names.slice(0, 2).join(', ')} and ${names.length - 2} more` : names.join(', ')}
        </Line>
      )}
      {person.country && <Line icon={MapPin} label="Country">{countryName(person.country)}</Line>}
      {!short && person.languages.length > 0 && <Line icon={Languages} label="Languages">{person.languages.map(languageName).join(', ')}</Line>}
    </ul>
  );
}

/** For a company account that isn't verified yet. */
export function DirectoryClosed() {
  return (
    <div className="space-y-4">
      <CompanyGateNotice />
      <p className="text-muted-foreground">The people directory opens for company accounts once the VOCHE Team has verified them.</p>
    </div>
  );
}

/** Everything other members can read about someone. name: how it is written, as the title of a window for example. */
export function PersonDetails({ person, name }: { person: DirectoryPerson; name?: ReactNode }) {
  return (
    <div className="min-w-0 space-y-4">
      <div className="flex items-center gap-3">
        <PersonPicture person={person} />
        <div className="min-w-0 space-y-1">
          {name ?? <p className="break-words text-lg font-semibold">{person.display_name}</p>}
          <p className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            {userTypeLabel(person.user_type)} <TrustBadge label={person.trust_label} />
          </p>
        </div>
      </div>
      <PersonFacts person={person} />
      {person.about && <p className="whitespace-pre-wrap break-words text-sm">{person.about}</p>}
      {person.topics.length > 0 && (
        <ul aria-label="Topics" className="flex flex-wrap gap-1.5">
          {person.topics.map(topic => <li key={topic} className="max-w-full"><Badge variant="secondary" className="max-w-full break-words">{topic}</Badge></li>)}
        </ul>
      )}
      {person.link && (
        <a href={person.link} target="_blank" rel="noopener noreferrer nofollow" className="inline-flex max-w-full items-center gap-1.5 text-sm font-medium text-primary-color hover:underline">
          <span className="min-w-0 break-all">{person.link.replace(/^https:\/\/(www\.)?/, '').replace(/\/$/, '')}</span>
          <ExternalLink size={14} className="shrink-0" aria-hidden="true" /><span className="sr-only">(opens in a new tab)</span>
        </a>
      )}
    </div>
  );
}
