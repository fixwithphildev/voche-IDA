import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, Briefcase, Users } from 'lucide-react';

/** Where "Sign in" leads: people with a VOCHE account and staff have separate logins. */
export default function SignInChoice() {
  return (
    <div className="container mx-auto p-4 md:p-8 max-w-3xl min-h-[60vh] flex flex-col justify-center animate-in fade-in duration-500">
      <div className="text-center space-y-2 mb-8">
        <h1 className="text-3xl font-semibold tracking-tight">Sign in to VOCHE</h1>
        <p className="text-muted-foreground">Choose the login that is for you.</p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <Choice to="/login" icon={<Users size={24} aria-hidden />} title="Public login">
          For patients, caregivers, health workers and everyone else with a VOCHE account.
        </Choice>
        <Choice to="/staff/login" icon={<Briefcase size={24} aria-hidden />} title="Staff login">
          For people who work for one of the bodies that run VOCHE. The first time, you need a code from IT or HR.
        </Choice>
      </div>

      <p className="mt-8 text-center text-sm text-muted-foreground">
        New to VOCHE? <Link to="/signup" className="font-semibold text-primary-color hover:underline">Sign up for free</Link>
      </p>
    </div>
  );
}

function Choice({ to, icon, title, children }: { to: string; icon: ReactNode; title: string; children: ReactNode }) {
  return (
    <Link
      to={to}
      className="group flex flex-col gap-3 rounded-2xl border border-[hsl(var(--border))] bg-card p-6 shadow-sm transition-colors hover:border-primary-color focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-color"
    >
      <span className="w-12 h-12 rounded-full bg-primary-color/10 text-primary-color flex items-center justify-center">{icon}</span>
      <span className="text-xl font-semibold">{title}</span>
      <span className="text-sm text-muted-foreground flex-1">{children}</span>
      <span className="inline-flex items-center gap-2 text-sm font-semibold text-primary-color">
        Continue <ArrowRight size={16} aria-hidden className="transition-transform group-hover:translate-x-1" />
      </span>
    </Link>
  );
}
