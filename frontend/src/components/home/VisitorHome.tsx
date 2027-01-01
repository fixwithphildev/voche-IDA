import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { HeartPulse, Lock, ShieldCheck, type LucideIcon } from 'lucide-react';
import { BrandArcs } from '../ui/BrandArcs';
import { Button } from '../ui/button';
import { Band, FRAME } from './Band';
import { Doors } from './Doors';
import { LatestNews } from './LatestNews';
import { Opening } from './Opening';
import { Questions } from './Questions';
import { Rooms } from './Rooms';
import { WhatIsOn } from './WhatIsOn';

const LINK = 'font-medium text-primary-color underline underline-offset-2';

const STEPS = [
  { title: 'Come in', text: 'Create one account. Patients, caregivers, health workers, researchers, students and organisations are all welcome.' },
  { title: 'Find your community', text: 'Each community has its own space. You can join more than one.' },
  { title: 'Take part', text: 'Ask questions, share what you know, join events and work together in groups.' },
];

/** The front page for people without an account, or who are not signed in: what VOCHE is, and what is open to everyone. */
export function VisitorHome() {
  return (
    <>
      <Opening />
      <div className="h-14 md:h-20" />
      <Doors />
      <Rooms />
      <LatestNews />
      <WhatIsOn />

      <Band title="What you can count on" className="bg-[#e3f5f3] dark:bg-[#0f2a30]">
        <ul className="grid grid-cols-1 gap-8 md:grid-cols-3 md:gap-10">
          <CountOn icon={Lock} title="Your information is not for sale">
            We never sell or trade it. The <Link to="/privacy" className={LINK}>Privacy Policy</Link> says who can see what.
          </CountOn>
          <CountOn icon={ShieldCheck} title="People look after VOCHE">
            Moderators and the VOCHE Team take care of it, and every member agrees to the <Link to="/code-of-conduct" className={LINK}>Code of Conduct</Link>.
          </CountOn>
          <CountOn icon={HeartPulse} title="Support, not medical advice">
            People share what they know and have lived through. For your own health, please ask your doctor.
          </CountOn>
        </ul>
      </Band>

      <Questions />
      <ComeIn />
    </>
  );
}

function CountOn({ icon: Icon, title, children }: { icon: LucideIcon; title: string; children: ReactNode }) {
  return (
    <li className="space-y-3">
      <span className="flex h-14 w-14 items-center justify-center rounded-full bg-card text-teal-color shadow-sm"><Icon size={26} strokeWidth={1.75} aria-hidden="true" /></span>
      <h3 className="text-xl font-semibold">{title}</h3>
      <p className="text-foreground/85">{children}</p>
    </li>
  );
}

/** The last word of the page: how to start. */
function ComeIn() {
  return (
    <section aria-labelledby="come-in" className={FRAME}>
      <div className="relative overflow-hidden rounded-3xl border border-white/10 bg-brand-ink p-6 text-white md:p-12">
        <BrandArcs className="-right-32 -top-40 h-96 w-96 opacity-25" />
        <div className="relative space-y-10">
          <h2 id="come-in" className="text-balance text-3xl font-semibold tracking-tight md:text-4xl">Three steps, and you are in</h2>
          <ol className="grid grid-cols-1 gap-8 md:grid-cols-3 md:gap-10">
            {STEPS.map(({ title, text }, index) => (
              <li key={title} className="space-y-2">
                <div aria-hidden="true" className="mb-4 flex items-center gap-4">
                  <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-brand-aqua text-lg font-semibold text-brand-ink">{index + 1}</span>
                  {index < STEPS.length - 1 && <span className="hidden h-0.5 flex-1 rounded-full bg-white/25 md:block" />}
                </div>
                <h3 className="text-xl font-semibold">{title}</h3>
                <p className="text-white/90">{text}</p>
              </li>
            ))}
          </ol>
          <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
            <Button asChild variant="hero" size="lg" className="text-base"><Link to="/signup">Create an account</Link></Button>
            <p>It is free. Already have one? <Link to="/sign-in" className="font-medium underline underline-offset-4">Sign in</Link></p>
          </div>
        </div>
      </div>
    </section>
  );
}
