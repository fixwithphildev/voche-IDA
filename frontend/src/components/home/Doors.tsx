import { useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, Building2, HandHeart, HeartPulse, Lock, Microscope, Stethoscope, type LucideIcon } from 'lucide-react';
import { BandTitle, FRAME } from './Band';
import { Carer, HealthWorker, Person, Team } from './Figures';

interface Visitor {
  name: string;
  icon: LucideIcon;
  /** The colour of the door and of who stands in it, and of the icon on the door. */
  door: string;
  sign: string;
  figure: ReactNode;
  title: string;
  text: string;
  /** account: you have to sign in for it */
  links: { to: string; label: string; account?: boolean }[];
}

const VISITORS: Visitor[] = [
  {
    name: 'Patients', icon: HeartPulse, door: 'fill-brand-coral', sign: 'text-brand-ink', figure: <Person />,
    title: 'You live with an illness, or want to help research',
    text: 'Find out which trials there are and what taking part means. You can also ask people who have been through the same.',
    links: [
      { to: '/trials', label: 'Search for a clinical trial' },
      { to: '/guides', label: 'Read what taking part means' },
      { to: '/community', label: 'Find people who understand' },
    ],
  },
  {
    name: 'Caregivers', icon: HandHeart, door: 'fill-[#6332b5]', sign: 'text-white', figure: <Carer />,
    title: 'You look after someone',
    text: 'Learn about their condition in plain words, and share what helps you and them. You use your own account for this.',
    links: [
      { to: '/topics', label: 'Learn about a condition' },
      { to: '/guides', label: 'See what to ask before a trial' },
      { to: '/community', label: 'Talk with other people' },
    ],
  },
  {
    name: 'Health workers', icon: Stethoscope, door: 'fill-brand-aqua', sign: 'text-brand-ink', figure: <HealthWorker cross="stroke-brand-ink" />,
    title: 'You are a doctor, nurse, pharmacist or another clinician',
    text: 'Look up trials for the people you treat and keep learning. When your licence is checked, others see that you are a verified health worker.',
    links: [
      { to: '/trials', label: 'Look up a trial' },
      { to: '/events', label: 'Join a webinar or a conference' },
      { to: '/resources', label: 'Use toolkits and reports' },
    ],
  },
  {
    name: 'Researchers', icon: Microscope, door: 'fill-brand-blue', sign: 'text-white', figure: <Person />,
    title: 'You run or support studies',
    text: 'Hear from patients before your plan is final, and find people and organisations to work with.',
    links: [
      { to: '/requests', label: 'Ask for patients’ views or a partner', account: true },
      { to: '/trials', label: 'See which trials are running' },
      { to: '/community', label: 'Meet others in the communities' },
    ],
  },
  {
    name: 'Organisations', icon: Building2, door: 'fill-brand-ink', sign: 'text-white', figure: <Team />,
    title: 'You are a patient group, an NGO, a public body or a company',
    text: 'Open a room of your own on VOCHE, with your members and your rules, and work with the others in the house.',
    links: [
      { to: '/communities/apply', label: 'Ask for your own community', account: true },
      { to: '/requests', label: 'Look for a partner', account: true },
      { to: '/events', label: 'See what is coming up' },
    ],
  },
];

/** One door per kind of visitor. The door that is chosen stands open, and next to it is what VOCHE has for them. */
export function Doors() {
  const [chosen, setChosen] = useState(0);
  const doors = useRef<(HTMLButtonElement | null)[]>([]);
  const { name, title, text, links } = VISITORS[chosen];

  const onKeyDown = (e: KeyboardEvent) => {
    const last = VISITORS.length - 1;
    const next = { ArrowRight: chosen === last ? 0 : chosen + 1, ArrowLeft: chosen === 0 ? last : chosen - 1, Home: 0, End: last }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    setChosen(next);
    doors.current[next]?.focus();
  };

  return (
    <section aria-labelledby="doors" className="bg-[#efe9fa] py-12 dark:bg-[#211a3d] md:py-16">
      <div className={`${FRAME} grid grid-cols-1 gap-8 lg:grid-cols-[minmax(0,1fr)_25rem] lg:gap-14`}>
        <div className="flex flex-col justify-between gap-10">
          <BandTitle id="doors" title="Which door is yours?" text="Choose who you are, and see what you can do here." />
          <div role="tablist" aria-label="Who you are" onKeyDown={onKeyDown} className="flex flex-wrap justify-center gap-y-6 sm:flex-nowrap sm:border-b-4 sm:border-brand-ink/80 dark:sm:border-zinc-400">
            {VISITORS.map((visitor, index) => {
              const isOpen = index === chosen;
              return (
                <button
                  key={visitor.name} ref={element => { doors.current[index] = element; }} type="button"
                  role="tab" id={`door-${index}`} aria-selected={isOpen} aria-controls="behind-the-door" tabIndex={isOpen ? 0 : -1}
                  onClick={() => setChosen(index)}
                  className="group flex w-1/3 cursor-pointer flex-col items-center justify-end gap-3 rounded-t-lg sm:w-1/5"
                >
                  <span className={`text-sm sm:text-base ${isOpen ? 'font-semibold underline decoration-2 underline-offset-4' : 'font-medium group-hover:underline group-hover:underline-offset-4'}`}>{visitor.name}</span>
                  <Door visitor={visitor} isOpen={isOpen} />
                </button>
              );
            })}
          </div>
        </div>

        <div role="tabpanel" id="behind-the-door" aria-labelledby={`door-${chosen}`} className="flex flex-col rounded-2xl bg-card p-6 shadow-md md:p-7 lg:min-h-[25.5rem]">
          <p className="text-sm font-medium text-purple-color">{name}</p>
          <h3 className="mt-1 text-balance text-xl font-semibold leading-snug">{title}</h3>
          <p className="mt-3 text-muted-foreground">{text}</p>
          <ul className="mt-auto divide-y divide-border pt-4">
            {links.map(({ to, label, account }) => (
              <li key={label}>
                <Link to={to} className="group flex min-h-12 items-center justify-between gap-3 py-2.5 font-medium text-primary-color">
                  <span>
                    <span className="group-hover:underline">{label}</span>
                    {account && <span className="flex items-center gap-1 text-xs font-normal text-muted-foreground"><Lock size={12} aria-hidden="true" />You need an account for this</span>}
                  </span>
                  <ArrowRight size={18} className="shrink-0 transition-transform group-hover:translate-x-1" aria-hidden="true" />
                </Link>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  );
}

/** A door in its frame: closed with a sign on it, or open with someone in it. */
function Door({ visitor: { icon: Icon, door, sign, figure }, isOpen }: { visitor: Visitor; isOpen: boolean }) {
  return (
    <svg viewBox="0 0 132 190" aria-hidden="true" className="h-auto w-[94%] max-w-[9rem] overflow-visible">
      <path d="M22 190 V16 A8 8 0 0 1 30 8 H114 A8 8 0 0 1 122 16 V190 Z" className="fill-white dark:fill-zinc-300" />
      {isOpen ? (
        <>
          <rect x={31} y={18} width={82} height={172} className="fill-[#fef3c7]" />
          <g transform="translate(74 186) scale(1.35)" className={door}>{figure}</g>
          <path d="M31 18 L4 32 V204 L31 190 Z" className={door} />
          <circle cx={10} cy={118} r={3.5} fill="#fff" />
        </>
      ) : (
        <>
          <rect x={31} y={18} width={82} height={172} className={`${door} transition-opacity group-hover:opacity-90`} />
          <Icon x={52} y={46} width={40} height={40} strokeWidth={1.75} className={sign} />
          <circle cx={102} cy={112} r={4.5} fill="#fff" />
        </>
      )}
    </svg>
  );
}
