import { Link } from 'react-router-dom';
import { Mail, Linkedin, Globe } from 'lucide-react';
import { isGroup, SITE_MENU, type MenuLink } from './menu/siteMenu';
import { VocheLogo } from './ui/VocheLogo';

const ROUND = 'rounded-xl bg-muted/60 p-2.5 text-muted-foreground transition-colors hover:bg-primary-muted hover:text-primary';
const LINK = 'inline-block py-1 text-sm text-foreground/80 transition-colors hover:text-primary-color hover:underline';
const SMALL = 'text-foreground/80 hover:text-primary-color hover:underline';

/** The same entries as in the menu: first the pages with a name of their own in the bar, then its lists. */
const COLUMNS: { label: string; links: MenuLink[] }[] = [
  { label: 'VOCHE', links: SITE_MENU.filter((entry): entry is MenuLink => !isGroup(entry)) },
  ...SITE_MENU.filter(isGroup),
];

export default function Footer() {
  return (
    <footer className="mt-12 border-t border-border">
      <div className="mx-auto max-w-[1280px] px-4 py-10 md:px-8">
        <div className="mb-10 grid grid-cols-1 gap-10 md:grid-cols-[minmax(0,1.3fr)_minmax(0,2fr)]">
          <div className="space-y-4">
            <Link to="/" className="block w-fit rounded-lg"><VocheLogo className="-ml-1.5 w-36" /></Link>
            <p className="max-w-xs text-sm leading-relaxed text-muted-foreground">
              Voices of Community for Health Equity. One door to every health community, hosted by the Infectious Disease Alliance.
            </p>
            <div className="flex items-center gap-3 pt-1">
              <a href="https://voche.org" target="_blank" rel="noreferrer" className={ROUND} aria-label="Website"><Globe size={18} /></a>
              <a href="https://linkedin.com" target="_blank" rel="noreferrer" className={ROUND} aria-label="LinkedIn"><Linkedin size={18} /></a>
              <a href="mailto:info@id-alliance.org" className={ROUND} aria-label="Email"><Mail size={18} /></a>
            </div>
          </div>

          <nav aria-label="All pages" className="grid grid-cols-2 gap-8 sm:grid-cols-3">
            {COLUMNS.map(({ label, links }) => (
              <div key={label} className="space-y-3">
                <h2 className="text-sm font-semibold">{label}</h2>
                <ul className="space-y-1">
                  {links.map(link => <li key={link.path}><Link to={link.path} className={LINK}>{link.label}</Link></li>)}
                </ul>
              </div>
            ))}
          </nav>
        </div>

        <div className="space-y-3 border-t border-border pt-6 text-center">
          <div className="flex flex-wrap justify-center gap-x-6 gap-y-2 text-sm">
            <Link to="/privacy" className={SMALL}>Privacy Policy</Link>
            <Link to="/terms" className={SMALL}>Terms of Service</Link>
            <Link to="/code-of-conduct" className={SMALL}>Code of Conduct</Link>
            <Link to="/staff/login" className={SMALL}>Staff login</Link>
          </div>
          <p className="text-xs text-muted-foreground">© {new Date().getFullYear()} VOCHE Platform. All rights reserved.</p>
        </div>
      </div>
    </footer>
  );
}
