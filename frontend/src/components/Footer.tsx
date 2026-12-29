import { Link } from 'react-router-dom';
import { Mail, Linkedin, Globe } from 'lucide-react';
import { VocheLogo } from './ui/VocheLogo';

export default function Footer() {
  return (
    <footer className="bg-transparent py-10 mt-12 relative overflow-hidden border-0">

      <div className="container px-4 lg:px-8 mx-auto relative z-10">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-12 mb-8">
          {/* Brand Column */}
          <div className="md:col-span-1 space-y-4">
            <Link to="/" className="block w-fit cursor-pointer rounded-lg">
              <VocheLogo className="w-36 -ml-1.5" />
            </Link>
            <p className="text-sm text-muted-foreground leading-relaxed max-w-xs">
              Voices of Community for Health Equity. One door to every health community, hosted by the Infectious Disease Alliance.
            </p>
            <div className="flex items-center gap-3 pt-1">
              <a
                href="https://voche.org"
                target="_blank"
                rel="noreferrer"
                className="p-2.5 rounded-xl bg-muted/60 hover:bg-primary-muted hover:text-primary transition-colors text-muted-foreground cursor-pointer"
                aria-label="Website"
              >
                <Globe size={18} />
              </a>
              <a
                href="https://linkedin.com"
                target="_blank"
                rel="noreferrer"
                className="p-2.5 rounded-xl bg-muted/60 hover:bg-primary-muted hover:text-primary transition-colors text-muted-foreground cursor-pointer"
                aria-label="LinkedIn"
              >
                <Linkedin size={18} />
              </a>
              <a
                href="mailto:info@id-alliance.org"
                className="p-2.5 rounded-xl bg-muted/60 hover:bg-primary-muted hover:text-primary transition-colors text-muted-foreground cursor-pointer"
                aria-label="Email"
              >
                <Mail size={18} />
              </a>
            </div>
          </div>

          {/* Platform Links (Split on Two Columns) */}
          <div className="md:col-span-2 space-y-4">
            <h2 className="font-bold text-xs uppercase tracking-widest text-muted-foreground">Platform</h2>
            <ul className="grid grid-cols-2 gap-x-8 gap-y-3">
              <li>
                <Link to="/" className="text-sm text-foreground/80 hover:text-primary-color dark:hover:text-primary-color hover:underline inline-block transition-colors cursor-pointer">
                  Home
                </Link>
              </li>
              <li>
                <Link to="/trials" className="text-sm text-foreground/80 hover:text-primary-color dark:hover:text-primary-color hover:underline inline-block transition-colors cursor-pointer">
                  Clinical Trials
                </Link>
              </li>
              <li>
                <Link to="/community" className="text-sm text-foreground/80 hover:text-primary-color dark:hover:text-primary-color hover:underline inline-block transition-colors cursor-pointer">
                  Communities
                </Link>
              </li>
              <li>
                <Link to="/news" className="text-sm text-foreground/80 hover:text-primary-color dark:hover:text-primary-color hover:underline inline-block transition-colors cursor-pointer">
                  News
                </Link>
              </li>
              <li>
                <Link to="/directory" className="text-sm text-foreground/80 hover:text-primary-color dark:hover:text-primary-color hover:underline inline-block transition-colors cursor-pointer">
                  People Directory
                </Link>
              </li>
              <li>
                <Link to="/resources" className="text-sm text-foreground/80 hover:text-primary-color dark:hover:text-primary-color hover:underline inline-block transition-colors cursor-pointer">
                  Health Resources
                </Link>
              </li>
              <li>
                <Link to="/events" className="text-sm text-foreground/80 hover:text-primary-color dark:hover:text-primary-color hover:underline inline-block transition-colors cursor-pointer">
                  Upcoming Events
                </Link>
              </li>
              <li>
                <Link to="/assistant" className="text-sm text-foreground/80 hover:text-primary-color dark:hover:text-primary-color hover:underline inline-block transition-colors cursor-pointer">
                  Voche Assistant
                </Link>
              </li>
              <li>
                <Link to="/staff/login" className="text-sm text-foreground/80 hover:text-primary-color dark:hover:text-primary-color hover:underline inline-block transition-colors cursor-pointer">
                  Staff login
                </Link>
              </li>
            </ul>
          </div>
        </div>

        {/* Bottom Banner */}
        <div className="pt-6 text-center border-0 space-y-3">
          <div className="flex flex-wrap justify-center gap-x-6 gap-y-2 text-sm">
            <Link to="/privacy" className="text-foreground/80 hover:text-primary-color hover:underline">Privacy Policy</Link>
            <Link to="/terms" className="text-foreground/80 hover:text-primary-color hover:underline">Terms of Service</Link>
            <Link to="/code-of-conduct" className="text-foreground/80 hover:text-primary-color hover:underline">Code of Conduct</Link>
          </div>
          <p className="text-xs text-muted-foreground">
            © {new Date().getFullYear()} VOCHE Platform. All rights reserved.
          </p>
        </div>
      </div>
    </footer>
  );
}
