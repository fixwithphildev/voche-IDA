import { useMemo, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, Loader2, LogIn, X } from 'lucide-react';
import { ConfirmDialog } from '../../components/community/ConfirmDialog';
import { DirectoryClosed } from '../../components/directory/PersonDetails';
import { InterestSelector } from '../../components/profile/InterestSelector';
import { badgeVariants } from '../../components/ui/badge';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { NativeSelect } from '../../components/ui/native-select';
import { Skeleton } from '../../components/ui/skeleton';
import { Textarea } from '../../components/ui/textarea';
import { useAuthContext } from '../../contexts/AuthContext';
import { useDirectoryClosed, useLeaveDirectory, useMyDirectoryProfile, useSaveDirectoryProfile } from '../../hooks/useDirectory';
import type { DirectoryText, MyDirectoryProfile } from '../../types/directory';
import { dashboardPathFor } from '../../utils/dashboard';
import { allCountries, allLanguages, languageName } from '../../utils/places';
import { isAdmin, userTypeLabel } from '../../utils/userTypes';

const MOST = 10; // languages, and topics
const LONGEST_ABOUT = 600;
const PATIENT_SIDE = ['patient', 'caregiver'];

/** /directory/me: ask to be in the people directory, change what it says, or leave it. */
export default function MyProfile() {
  const { isAuthenticated, isLoading, openAuthModal } = useAuthContext();
  const mine = useMyDirectoryProfile();
  const closed = useDirectoryClosed();

  return (
    <div className="mx-auto max-w-3xl space-y-6 pb-12">
      <Link to="/directory" className="inline-flex items-center gap-2 text-sm font-medium text-muted-foreground hover:text-foreground">
        <ArrowLeft size={16} aria-hidden="true" /> People directory
      </Link>
      <div>
        <h1 className="text-3xl font-bold">My profile in the directory</h1>
        <p className="text-muted-foreground">Other members can only find you here if you ask for it. You can leave at any time.</p>
      </div>
      {!isAuthenticated && !isLoading ? (
        <Card className="space-y-3 p-8 text-center">
          <p className="font-semibold">Sign in to add your profile</p>
          <Button className="cursor-pointer" onClick={() => openAuthModal('Sign in to your Voche account to add your profile.')}><LogIn /> Sign in</Button>
        </Card>
      ) : closed ? <DirectoryClosed /> : mine.data ? <ProfileForm mine={mine.data} />
        : mine.error ? <p role="alert" className="text-muted-foreground">Your profile could not be loaded. Please try again later.</p>
          : <Skeleton className="h-96 w-full rounded-xl" />}
    </div>
  );
}

const textOf = ({ role_title, country, about, languages, topics, link }: DirectoryText) => ({
  role_title: role_title ?? '', country: country ?? '', about: about ?? '', languages, topics, link: link ?? '',
});
type Draft = ReturnType<typeof textOf>;

/** The same rule as the server: new words are read by the VOCHE Team first, fewer words are not. */
function saysMore(before: Draft, now: Draft): boolean {
  return (['role_title', 'about', 'link'] as const).some(name => now[name].trim() && now[name].trim() !== before[name])
    || now.topics.some(topic => !before.topics.includes(topic));
}

function ProfileForm({ mine }: { mine: MyDirectoryProfile }) {
  const { user } = useAuthContext();
  const saved = useMemo(() => textOf(mine), [mine]);
  const [draft, setDraft] = useState(saved);
  const [leaving, setLeaving] = useState(false);
  const save = useSaveDirectoryProfile();
  const leave = useLeaveDirectory();
  const countries = useMemo(allCountries, []);
  const languages = useMemo(allLanguages, []);
  const set = (change: Partial<Draft>) => setDraft(old => ({ ...old, ...change }));

  const company = user?.user_type === 'industry';
  const patientSide = PATIENT_SIDE.includes(user?.user_type ?? '');
  const changed = JSON.stringify(draft) !== JSON.stringify(saved);
  const waitsAgain = mine.status === 'listed' && !isAdmin(user) && saysMore(saved, draft);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(draft, { onSuccess: result => setDraft(textOf(result)) });
  };

  return (
    <>
      <Status mine={mine} />
      <Card className="p-6">
        <form onSubmit={submit} className="space-y-6">
          <div className="space-y-2 rounded-xl border border-border bg-muted/30 p-4 text-sm">
            <p className="font-medium">Who sees what</p>
            <ul className="list-disc space-y-1 pl-5 text-muted-foreground">
              <li>
                Signed-in members see your name, your picture, what kind of member you are
                (<strong className="text-foreground">{userTypeLabel(user?.user_type)}</strong>)
                {mine.organisations.length > 0 && <>, your organisations ({mine.organisations.map(({ name }) => name).join(', ')})</>} and what you write here.
              </li>
              {patientSide && <li>This means others will know that you are a {user?.user_type}. Companies can't find you here.</li>}
              {company && <li>Patients and caregivers can't find you here, and you can't find them.</li>}
              <li>Your email address, health condition and licence number are never shown.</li>
              <li>People you blocked can't see you.</li>
              {mine.organisations.length > 0 && !company && (
                <li>To hide your organisations, switch off "Show my organisations" on your <Link to={`${dashboardPathFor(user?.user_type)}?tab=privacy`} className="font-medium text-primary-color hover:underline">dashboard</Link>.</li>
              )}
            </ul>
          </div>
          <p className="text-sm text-muted-foreground">Everything below is optional.</p>

          <div className="grid gap-6 sm:grid-cols-2">
            <div className="space-y-2">
              <Label htmlFor="directory-role">Role</Label>
              <Input id="directory-role" value={draft.role_title} maxLength={120} placeholder="e.g. Community nurse" onChange={e => set({ role_title: e.target.value })} />
            </div>
            <div className="space-y-2">
              <Label htmlFor="directory-country">Country</Label>
              <NativeSelect id="directory-country" value={draft.country} onChange={e => set({ country: e.target.value })}>
                <option value="">Not shown</option>
                {countries.map(({ code, name }) => <option key={code} value={code}>{name}</option>)}
              </NativeSelect>
            </div>
          </div>

          <div className="space-y-2">
            <Label htmlFor="directory-about">About you</Label>
            <Textarea
              id="directory-about" rows={4} value={draft.about} maxLength={LONGEST_ABOUT} aria-describedby="directory-about-hint"
              onChange={e => set({ about: e.target.value })}
            />
            <p id="directory-about-hint" className="text-xs text-muted-foreground">
              What you do, and what others can contact you about. Please don't write health details or phone numbers. {draft.about.length} of {LONGEST_ABOUT} characters.
            </p>
          </div>

          <div className="space-y-2">
            <Label htmlFor="directory-language">Languages you speak</Label>
            {draft.languages.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {draft.languages.map(code => (
                  <button
                    key={code} type="button" aria-label={`Remove ${languageName(code)}`}
                    className={badgeVariants({ className: 'cursor-pointer gap-1 py-1 pl-3 pr-2 text-sm hover:bg-destructive hover:text-destructive-foreground' })}
                    onClick={() => {
                      set({ languages: draft.languages.filter(other => other !== code) });
                      document.getElementById('directory-language')?.focus();
                    }}
                  >
                    {languageName(code)} <X size={14} aria-hidden="true" />
                  </button>
                ))}
              </div>
            )}
            <NativeSelect
              id="directory-language" className="sm:max-w-xs" value="" disabled={draft.languages.length >= MOST}
              onChange={e => e.target.value && set({ languages: [...draft.languages, e.target.value] })}
            >
              <option value="">{draft.languages.length >= MOST ? `At most ${MOST} languages` : 'Add a language'}</option>
              {languages.filter(({ code }) => !draft.languages.includes(code)).map(({ code, name }) => <option key={code} value={code}>{name}</option>)}
            </NativeSelect>
          </div>

          <InterestSelector
            selectedInterests={draft.topics} onChange={topics => set({ topics })} isEditing
            title="Topics" most={MOST}
            hint={patientSide ? 'What you want to talk about. Others may guess from this what health condition you live with or care for.' : 'What you work on or want to talk about.'}
          />

          <div className="space-y-2">
            <Label htmlFor="directory-link">Link</Label>
            <Input
              id="directory-link" type="url" inputMode="url" value={draft.link} maxLength={300} pattern="https://.+" title="Start the link with https://"
              placeholder="https://www.linkedin.com/in/your-name" onChange={e => set({ link: e.target.value })}
            />
          </div>

          {waitsAgain && (
            <p role="status" className="rounded-xl border border-amber-500/40 bg-amber-500/5 p-4 text-sm">
              The VOCHE Team reads new text first. Until then, other members can't find you in the directory.
            </p>
          )}
          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" className="cursor-pointer gap-2" disabled={save.isPending || (!!mine.status && !changed && mine.status !== 'refused')}>
              {save.isPending && <Loader2 size={16} className="animate-spin" />}
              {mine.status === null ? 'Add me to the directory' : mine.status === 'refused' ? 'Send it again' : 'Save'}
            </Button>
            {mine.status && (
              <Button type="button" variant="outline" className="cursor-pointer" onClick={() => setLeaving(true)}>Take me out</Button>
            )}
          </div>
        </form>
      </Card>
      <ConfirmDialog
        open={leaving}
        title="Leave the directory?"
        text="Other members can no longer find you here, and what you wrote on this page is deleted. Your account stays as it is."
        yes="Yes, take me out"
        pending={leave.isPending}
        onClose={() => setLeaving(false)}
        onYes={() => leave.mutate(undefined, {
          onSuccess: () => setDraft({ role_title: '', country: '', about: '', languages: [], topics: [], link: '' }),
          onSettled: () => setLeaving(false),
        })}
      />
    </>
  );
}

function Status({ mine }: { mine: MyDirectoryProfile }) {
  if (!mine.status) return null;
  const refused = mine.status === 'refused';
  return (
    <div role="status" className={`rounded-xl border p-4 text-sm ${refused ? 'border-amber-500/40 bg-amber-500/5' : 'border-border bg-muted/30'}`}>
      <p className="font-semibold">
        {refused ? "You aren't in the directory" : mine.status === 'listed' ? 'You are in the directory' : 'Waiting for the VOCHE Team'}
      </p>
      <p className="text-muted-foreground">
        {refused ? <>The VOCHE Team wrote: "{mine.reason}" You can change your profile and send it again.</>
          : mine.status === 'listed' ? 'Other signed-in members can find you.'
            : 'The team reads every profile before others can see it. You get a notification.'}
      </p>
    </div>
  );
}
