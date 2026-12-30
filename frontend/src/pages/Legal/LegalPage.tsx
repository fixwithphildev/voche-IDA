import { useEffect, type ReactNode } from 'react';
import { useLocation } from 'react-router-dom';
import { PageHeader } from '../../components/ui/PageHeader';

// Change this whenever the wording of the privacy policy or the terms changes.
export const LEGAL_UPDATED = '30 December 2026';
export const LEGAL_EMAIL = 'info@id-alliance.org';

export interface LegalSection {
  id: string;
  title: string;
  body: ReactNode;
}

interface LegalPageProps {
  title: string;
  description: string;
  /** If this page has its own date */
  updated?: string;
  sections: LegalSection[];
}

/** A long page of numbered sections with a list of contents: the privacy policy, the terms and the code of conduct. */
export default function LegalPage({ title, description, updated = LEGAL_UPDATED, sections }: LegalPageProps) {
  const { hash } = useLocation();
  useEffect(() => { // a link from another page can point at one section
    const section = hash && document.getElementById(hash.slice(1));
    if (section) section.scrollIntoView();
    else window.scrollTo(0, 0);
  }, [hash]);

  return (
    <div className="max-w-4xl mx-auto pb-12">
      <PageHeader title={title} description={description} />

      <p className="text-sm text-muted-foreground mb-6">Last updated: {updated}</p>

      <nav aria-label="On this page" className="rounded-2xl bg-muted/40 p-6 mb-10">
        <h2 className="text-sm font-semibold mb-3">On this page</h2>
        <ol className="grid sm:grid-cols-2 gap-x-8 gap-y-2 text-sm list-decimal list-inside text-muted-foreground">
          {sections.map(section => (
            <li key={section.id}>
              <a href={`#${section.id}`} className="text-primary-color hover:underline">{section.title}</a>
            </li>
          ))}
        </ol>
      </nav>

      <div className="space-y-10">
        {sections.map((section, index) => (
          <section key={section.id} id={section.id} className="scroll-mt-24">
            <h2 className="text-xl font-semibold mb-3">{index + 1}. {section.title}</h2>
            <div className="space-y-3 leading-relaxed text-foreground/90 [&_ul]:list-disc [&_ul]:pl-6 [&_ul]:space-y-2 [&_a]:text-primary-color [&_a]:underline">
              {section.body}
            </div>
          </section>
        ))}
      </div>
    </div>
  );
}

export function ContactEmail() {
  return <a href={`mailto:${LEGAL_EMAIL}`}>{LEGAL_EMAIL}</a>;
}
