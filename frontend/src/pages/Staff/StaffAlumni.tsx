import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { AlertTriangle, ExternalLink, GraduationCap, Mail, Search } from 'lucide-react';
import { Card } from '../../components/ui/card';
import { Input } from '../../components/ui/input';
import { staffService, type StaffMe } from '../../services/staffService';
import { EmptyState, LoadingCards, ToneBadge } from '../Admin/AdminParts';
import { dayText, STAFF_KEY } from './staffRoles';

/** An address or a link is something to click, and other text is shown as it is. */
function Contact({ contact }: { contact: string }) {
  const link = 'text-sm text-primary hover:underline inline-flex items-center gap-1.5 break-all';
  if (/^https?:\/\/\S+$/i.test(contact)) {
    return <a href={contact} target="_blank" rel="noopener noreferrer" className={link}><ExternalLink size={14} className="shrink-0" aria-hidden /> {contact.replace(/^https?:\/\/(www\.)?/i, '')}</a>;
  }
  if (/^[^\s@]+@[^\s@]+$/.test(contact)) return <a href={`mailto:${contact}`} className={link}><Mail size={14} className="shrink-0" aria-hidden /> {contact}</a>;
  return <p className="text-sm break-words">{contact}</p>;
}

/** Former colleagues who agreed to be found. HR and management see everyone who has left. */
export default function StaffAlumni({ me }: { me: StaffMe }) {
  const [search, setSearch] = useState('');
  const alumni = useQuery({ queryKey: [...STAFF_KEY, 'alumni'], queryFn: staffService.alumni });
  if (alumni.isLoading) return <LoadingCards />;
  if (!alumni.data) return <EmptyState icon={<AlertTriangle size={22} />} title="Could not load the alumni" text="Check your connection and try again." />;
  if (alumni.data.length === 0) {
    return (
      <EmptyState
        icon={<GraduationCap size={22} />} title="No alumni yet"
        text={me.sees_records ? 'People are here once they have left.' : 'Former colleagues are here if they agreed to it when they left.'}
      />
    );
  }

  const words = search.trim().toLowerCase();
  const shown = alumni.data.filter(p => !words || [p.full_name, p.job_title, p.department_name].some(text => text?.toLowerCase().includes(words)));
  return (
    <div className="space-y-4">
      <div className="relative w-full sm:w-64">
        <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" aria-hidden />
        <Input value={search} onChange={e => setSearch(e.target.value)} placeholder="Name, job title or department" aria-label="Search the alumni" className="pl-8" />
      </div>
      {me.sees_records && (
        <p className="text-sm text-muted-foreground">You see everyone who has left. Colleagues only see those without the label "Only HR and management".</p>
      )}
      {shown.length === 0 ? <EmptyState icon={<GraduationCap size={22} />} title="Nobody matches" text="Try another name." /> : (
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {shown.map(p => (
            <li key={p.staff_id}>
              <Card className="p-5 h-full flex flex-col gap-2">
                <div>
                  <h2 className="font-semibold leading-snug break-words">{p.full_name}</h2>
                  <p className="text-sm text-muted-foreground break-words">{p.job_title || 'No job title'}</p>
                </div>
                <p className="text-sm text-muted-foreground break-words">
                  {[p.department_name, me.bodies.length > 1 && (p.body_name ?? 'All bodies')].filter(Boolean).join(' · ')}
                </p>
                <p className="text-sm text-muted-foreground">Until {dayText(p.left_on)}</p>
                {p.contact && <Contact contact={p.contact} />}
                {!p.show_as_alumni && <div className="mt-auto pt-1"><ToneBadge tone="gray">Only HR and management</ToneBadge></div>}
              </Card>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
