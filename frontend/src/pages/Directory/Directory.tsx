import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ChevronLeft, ChevronRight, LogIn, Search, UserPlus, UsersRound } from 'lucide-react';
import { TrustBadge } from '../../components/blocks/TrustBadge';
import { PersonDialog } from '../../components/directory/PersonDialog';
import { DirectoryClosed, PersonFacts, PersonPicture } from '../../components/directory/PersonDetails';
import { PageHeader } from '../../components/ui/PageHeader';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { CardLink } from '../../components/ui/CardLink';
import { Input } from '../../components/ui/input';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../../components/ui/select';
import { Skeleton } from '../../components/ui/skeleton';
import { useAuthContext } from '../../contexts/AuthContext';
import { useDirectoryClosed, useDirectoryFilters, useDirectorySearch, useMyDirectoryProfile } from '../../hooks/useDirectory';
import type { DirectoryPerson } from '../../types/directory';
import { countryName } from '../../utils/places';
import { userTypeLabel } from '../../utils/userTypes';

const FILTERS = ['type', 'country', 'organisation', 'community'] as const;
type Filter = (typeof FILTERS)[number];

/** /directory: members who asked to be found. What is searched and who is open are in the address, so that a link shows the same. */
export default function Directory() {
  const { isAuthenticated, isLoading, openAuthModal } = useAuthContext();
  const { data: mine } = useMyDirectoryProfile();
  const closed = useDirectoryClosed();

  return (
    <div className="space-y-6 pb-12">
      <PageHeader
        title="People directory"
        description="Find other members by name, role, country or organisation. Only people who asked to be listed are here."
        action={isAuthenticated && !closed && (
          <Button asChild size="lg" variant="hero">
            <Link to="/directory/me"><UserPlus /> {mine?.status ? 'My profile here' : 'Add my profile'}</Link>
          </Button>
        )}
      />
      {closed ? <DirectoryClosed /> : isAuthenticated ? <People /> : isLoading ? <Cards /> : (
        <Card className="space-y-3 p-8 text-center">
          <p className="text-lg font-semibold">Sign in to see the directory</p>
          <p className="mx-auto max-w-xl text-muted-foreground">Only members can look in it. Nobody is listed without asking for it.</p>
          <Button className="cursor-pointer" onClick={() => openAuthModal('Sign in to your Voche account to see the people directory.')}>
            <LogIn /> Sign in
          </Button>
        </Card>
      )}
    </div>
  );
}

function People() {
  const [params, setParams] = useSearchParams();
  const asked = params.get('q') ?? '';
  const [typed, setTyped] = useState(asked);
  const page = Math.max(1, Number(params.get('page')) || 1);
  const filter = (name: Filter) => params.get(name) ?? undefined;
  const search = {
    q: asked || undefined, user_type: filter('type'), country: filter('country'), organisation_id: filter('organisation'),
    community: filter('community'), page,
  };
  const { data, isLoading, isFetching, error } = useDirectorySearch(search);
  const { data: choices } = useDirectoryFilters();
  const { data: mine } = useMyDirectoryProfile();

  const change = (values: Record<string, string | undefined>, push = false) => setParams(old => {
    const next = new URLSearchParams(old);
    Object.entries(values).forEach(([name, value]) => (value ? next.set(name, value) : next.delete(name)));
    return next;
  }, { replace: !push });

  useEffect(() => {
    if (typed.trim() === asked) return;
    const timer = setTimeout(() => change({ q: typed.trim() || undefined, page: undefined }), 400);
    return () => clearTimeout(timer);
  }, [typed, asked]); // eslint-disable-line react-hooks/exhaustive-deps

  const filtered = !!asked || FILTERS.some(name => params.has(name));
  const clear = () => {
    setTyped('');
    change(Object.fromEntries(['q', 'page', ...FILTERS].map(name => [name, undefined])));
  };
  const select = (name: Filter, label: string, all: string, options: { value: string; label: string }[]) => (
    <Select value={params.get(name) ?? 'all'} onValueChange={value => change({ [name]: value === 'all' ? undefined : value, page: undefined })}>
      <SelectTrigger aria-label={label}><SelectValue /></SelectTrigger>
      <SelectContent className="max-w-[calc(100vw-2rem)]">
        <SelectItem value="all">{all}</SelectItem>
        {options.map(option => <SelectItem key={option.value} value={option.value}>{option.label}</SelectItem>)}
      </SelectContent>
    </Select>
  );
  const pages = data?.meta.pages ?? 1;

  return (
    <>
      {(mine?.status === 'pending' || mine?.status === 'refused') && (
        <p role="status" className={`rounded-xl border p-4 text-sm ${mine.status === 'refused' ? 'border-amber-500/40 bg-amber-500/5' : 'border-border bg-muted/30'}`}>
          {mine.status === 'pending'
            ? 'Your own profile is waiting: the VOCHE Team reads it before others can see it. '
            : "You aren't listed: the VOCHE Team asks you to change your profile. "}
          <Link to="/directory/me" className="font-medium text-primary-color hover:underline">{mine.status === 'pending' ? 'See it' : 'See why'}</Link>
        </p>
      )}

      <Card className="space-y-3 p-4">
        <div className="relative">
          <Search className="absolute left-3 top-3.5 h-4 w-4 text-muted-foreground" aria-hidden="true" />
          <Input
            type="search" aria-label="Search people" placeholder="Name, role or topic" value={typed} maxLength={100}
            onChange={e => setTyped(e.target.value)} className="h-11 pl-10"
          />
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {select('type', 'Kind of member', 'All members', (choices?.user_types ?? []).map(value => ({ value, label: userTypeLabel(value) })))}
          {select('country', 'Country', 'All countries', (choices?.countries ?? [])
            .map(value => ({ value, label: countryName(value) })).sort((a, b) => a.label.localeCompare(b.label)))}
          {select('organisation', 'Organisation', 'All organisations', (choices?.organisations ?? []).map(({ id, name }) => ({ value: id, label: name })))}
          {select('community', 'Community', 'All communities', (choices?.communities ?? [])
            .map(({ slug, name, parent_name }) => ({ value: slug, label: parent_name ? `${parent_name}: ${name}` : name })))}
        </div>
        {choices && !choices.communities.length && (
          <p className="text-xs text-muted-foreground">You can also search in a <Link to="/community" className="font-medium text-primary-color hover:underline">community</Link> once you are in it.</p>
        )}
      </Card>

      {isLoading ? <Cards /> : error || !data ? (
        <Card className="border-dashed p-10 text-center" role="alert">
          <p className="font-semibold">The directory couldn't be loaded</p>
          <p className="text-sm text-muted-foreground">{(error as { message?: string } | null)?.message ?? 'Check your connection and try again.'}</p>
          {filtered && <Button variant="outline" className="mt-4 cursor-pointer" onClick={clear}>Clear the search</Button>}
        </Card>
      ) : data.data.length === 0 ? (
        <Card className="space-y-2 border-dashed p-10 text-center">
          <UsersRound className="mx-auto text-muted-foreground" aria-hidden="true" />
          <p className="font-semibold" role="status">{filtered ? 'Nobody found' : 'Nobody is listed yet'}</p>
          <p className="mx-auto max-w-md text-sm text-muted-foreground">
            {filtered ? 'Try fewer words. To search by country, use the list of countries. Not every member is in the directory.' : 'You could be the first.'}
          </p>
          {filtered && <Button variant="outline" className="cursor-pointer" onClick={clear}>Clear the search</Button>}
        </Card>
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm text-muted-foreground" role="status">
              {data.meta.total} {data.meta.total === 1 ? 'person' : 'people'}{isFetching && ' · updating…'}
            </p>
            {filtered && <Button variant="ghost" size="sm" className="cursor-pointer" onClick={clear}>Clear the search</Button>}
          </div>
          <ul className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {data.data.map(person => (
              <PersonCard key={person.user_id} person={person} to={withPerson(params, person.user_id)} onOpen={() => change({ person: person.user_id }, true)} />
            ))}
          </ul>
          {pages > 1 && (
            <nav aria-label="Pages" className="flex items-center justify-center gap-3">
              <Button variant="outline" size="sm" className="cursor-pointer" disabled={page <= 1} onClick={() => change({ page: page > 2 ? String(page - 1) : undefined }, true)}><ChevronLeft /> Previous</Button>
              <span className="text-sm text-muted-foreground">Page {page} of {pages}</span>
              <Button variant="outline" size="sm" className="cursor-pointer" disabled={page >= pages} onClick={() => change({ page: String(page + 1) }, true)}>Next <ChevronRight /></Button>
            </nav>
          )}
        </>
      )}
      <PersonDialog userId={params.get('person')} onClose={() => change({ person: undefined })} />
    </>
  );
}

function withPerson(params: URLSearchParams, userId: string): string {
  const next = new URLSearchParams(params);
  next.set('person', userId);
  return `/directory?${next}`;
}

function PersonCard({ person, to, onOpen }: { person: DirectoryPerson; to: string; onOpen: () => void }) {
  return (
    <li className="min-w-0">
      <Card onClick={onOpen} className="h-full cursor-pointer space-y-3 p-5 transition-shadow hover:shadow-md">
        <div className="flex items-center gap-3">
          <PersonPicture person={person} />
          <div className="min-w-0">
            <h2 className="break-words font-semibold"><CardLink to={to}>{person.display_name}</CardLink>{person.is_me && <span className="text-xs font-normal text-muted-foreground"> (you)</span>}</h2>
            <p className="text-sm text-muted-foreground">{userTypeLabel(person.user_type)}</p>
          </div>
        </div>
        <TrustBadge label={person.trust_label} />
        <PersonFacts person={person} short />
        {person.about && <p className="line-clamp-2 break-words text-sm text-muted-foreground">{person.about}</p>}
      </Card>
    </li>
  );
}

function Cards() {
  return (
    <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3" aria-busy="true">
      {[0, 1, 2].map(i => <Skeleton key={i} className="h-44 w-full rounded-xl" />)}
    </div>
  );
}
