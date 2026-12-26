import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { AlertTriangle, BookOpen, ExternalLink, Pencil, Plus, Trash2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type StaffLink, type StaffMe } from '../../services/staffService';
import { DecisionDialog, EmptyState, LoadingCards } from '../Admin/AdminParts';
import LinkDialog from './LinkDialog';
import { ALL_LINK_KINDS, hostOf, LINK_KINDS } from './linkKinds';
import PickOne from './PickOne';
import { dayText, newsFor, shortName, STAFF_KEY } from './staffRoles';

/** The handbook and the policies, reports, templates, Drive folders and Slack channels. */
export default function StaffLinks({ me }: { me: StaffMe }) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [open, setOpen] = useState<StaffLink | 'new' | null>(null);
  const [removing, setRemoving] = useState<StaffLink | null>(null);
  const [bodyId, setBodyId] = useState('');
  const links = useQuery({ queryKey: [...STAFF_KEY, 'links'], queryFn: staffService.links });
  const remove = useMutation({
    mutationFn: (l: StaffLink) => staffService.removeLink(l.id),
    onSuccess: async (_, l) => { await queryClient.invalidateQueries({ queryKey: [...STAFF_KEY, 'links'] }); toast.success(`${l.title} is removed`); },
    onError: (err) => handleError(err, 'The link could not be removed.'),
    onSettled: () => setRemoving(null),
  });

  if (links.isLoading) return <LoadingCards />;
  if (!links.data) return <EmptyState icon={<AlertTriangle size={22} />} title="Could not load the links" text="Check your connection and try again." />;

  const { audiences, can_add_policies } = links.data;
  const shown = links.data.links.filter(l => !bodyId || !l.org_id || l.org_id === bodyId);
  const severalBodies = me.bodies.length > 1;
  return (
    <section className="space-y-8">
      {(severalBodies || audiences.length > 0) && (
        <div className="flex flex-wrap items-end justify-between gap-3">
          {severalBodies && (
            <div className="w-full sm:w-56">
              <PickOne
                id="links-body" label="What a body sees" none="All bodies" value={bodyId} onChange={setBodyId}
                options={me.bodies.map(b => ({ id: b.org_id, name: shortName(b) }))}
              />
            </div>
          )}
          {audiences.length > 0 && <Button className="w-full sm:w-auto" onClick={() => setOpen('new')}><Plus /> Add a link</Button>}
        </div>
      )}

      {shown.length === 0 ? (
        <EmptyState
          icon={<BookOpen size={22} />} title="No links yet"
          text={audiences.length > 0 ? 'Add the first one, such as a Drive folder or a Slack channel of your team.'
            : 'The handbook, the policies and the links to Google Drive and Slack come here. HR and your lead add them.'}
        />
      ) : ALL_LINK_KINDS.map(kind => ({ kind, list: shown.filter(l => l.kind === kind) })).filter(g => g.list.length > 0).map(({ kind, list }) => {
        const { icon: Icon, many, tone } = LINK_KINDS[kind];
        return (
          <div key={kind} className="space-y-3">
            <h2 className="text-lg font-semibold flex items-center gap-2.5">
              <span className={`rounded-lg p-2 ${tone}`}><Icon size={16} aria-hidden /></span> {many}
            </h2>
            <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {list.map(l => <li key={l.id}><LinkCard link={l} severalBodies={severalBodies} onEdit={() => setOpen(l)} onRemove={() => setRemoving(l)} /></li>)}
            </ul>
          </div>
        );
      })}

      {open && (
        <LinkDialog
          key={open === 'new' ? 'new' : open.id} link={open === 'new' ? null : open} audiences={audiences} canAddPolicies={can_add_policies}
          onClose={() => setOpen(null)}
        />
      )}
      <DecisionDialog
        config={removing && {
          title: `Remove ${removing.title}?`, description: 'The link disappears here for everyone. What it leads to stays where it is.',
          confirmLabel: 'Remove', destructive: true, reason: 'none',
        }}
        pending={remove.isPending} onCancel={() => setRemoving(null)} onConfirm={() => { if (removing) remove.mutate(removing); }}
      />
    </section>
  );
}

/** The whole card opens the link, except its buttons. */
function LinkCard({ link: l, severalBodies, onEdit, onRemove }: { link: StaffLink; severalBodies: boolean; onEdit: () => void; onRemove: () => void }) {
  return (
    <Card className="relative p-5 h-full flex flex-col gap-2 transition-colors hover:border-primary-color/50">
      <h3 className="font-semibold leading-snug break-words">
        <a href={l.link} target="_blank" rel="noopener noreferrer" className="hover:text-primary-color after:absolute after:inset-0 after:rounded-[inherit]">
          {l.title} <ExternalLink size={14} className="inline align-baseline text-muted-foreground" aria-label="(opens in a new tab)" />
        </a>
      </h3>
      {l.dated && <p className="text-sm">{l.version && `Version ${l.version} · `}{dayText(l.dated)}</p>}
      {l.text && <p className="text-sm break-words whitespace-pre-line">{l.text}</p>}
      <p className="text-sm text-muted-foreground break-words">For {newsFor(l, severalBodies)} · {hostOf(l.link)}</p>
      {l.can_edit && (
        <div className="relative w-fit flex flex-wrap gap-2 mt-auto pt-1">
          <Button variant="outline" size="sm" onClick={onEdit} aria-label={`Change ${l.title}`}><Pencil /> Change</Button>
          <Button variant="outline" size="sm" onClick={onRemove} aria-label={`Remove ${l.title}`} title="Remove"><Trash2 /></Button>
        </div>
      )}
    </Card>
  );
}
