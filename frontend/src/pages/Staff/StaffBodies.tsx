import { useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { Globe, Loader2, Mail, MapPin, Pencil, Users } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '../../components/ui/dialog';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { Textarea } from '../../components/ui/textarea';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type StaffBody } from '../../services/staffService';
import { ToneBadge } from '../Admin/AdminParts';
import { useDialogClasses } from '../Admin/adminUtils';
import { ROLES, shortName, STAFF_KEY } from './staffRoles';

export default function StaffBodies({ bodies, onShowPeople }: { bodies: StaffBody[]; onShowPeople: (orgId: string) => void }) {
  const [editing, setEditing] = useState<StaffBody | null>(null);

  return (
    <>
      <div className="grid gap-4 md:grid-cols-2">
        {bodies.map(body => (
          <Card key={body.org_id} className="p-6 flex flex-col gap-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 className="text-lg font-semibold leading-snug">{body.name}</h2>
                {body.short_name && <p className="text-sm text-muted-foreground">{body.short_name}</p>}
              </div>
              {body.my_role && <ToneBadge tone={ROLES[body.my_role].tone}>{ROLES[body.my_role].label}</ToneBadge>}
            </div>

            <p className="text-sm text-muted-foreground whitespace-pre-line">
              {body.description || 'No description yet.'}
            </p>

            <ul className="text-sm space-y-1.5">
              <li className="flex items-center gap-2"><MapPin size={15} className="shrink-0 text-muted-foreground" aria-hidden /> {body.country}</li>
              <li className="flex items-center gap-2 min-w-0">
                <Mail size={15} className="shrink-0 text-muted-foreground" aria-hidden />
                <a href={`mailto:${body.contact_email}`} className="text-primary hover:underline break-all">{body.contact_email}</a>
              </li>
              {body.website && (
                <li className="flex items-center gap-2 min-w-0">
                  <Globe size={15} className="shrink-0 text-muted-foreground" aria-hidden />
                  <a href={body.website} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline break-all">
                    {body.website.replace(/^https?:\/\//i, '').replace(/\/$/, '')}
                  </a>
                </li>
              )}
            </ul>

            <div className="flex flex-wrap gap-2 mt-auto pt-2">
              <Button variant="outline" size="sm" onClick={() => onShowPeople(body.org_id)}>
                <Users /> {body.staff_count} {body.staff_count === 1 ? 'person' : 'people'}
              </Button>
              {body.can_edit && (
                <Button variant="outline" size="sm" onClick={() => setEditing(body)} aria-label={`Edit the details of ${body.name}`}>
                  <Pencil /> Edit details
                </Button>
              )}
            </div>
          </Card>
        ))}
      </div>
      {editing && <EditBody key={editing.org_id} body={editing} onClose={() => setEditing(null)} />}
    </>
  );
}

function EditBody({ body, onClose }: { body: StaffBody; onClose: () => void }) {
  const classes = useDialogClasses();
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [form, setForm] = useState({
    description: body.description ?? '', website: body.website ?? '', contact_email: body.contact_email, country: body.country,
  });
  const set = (name: keyof typeof form) => (e: { target: { value: string } }) => setForm(f => ({ ...f, [name]: e.target.value }));

  const save = useMutation({
    mutationFn: () => staffService.updateBody(body.org_id, form),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: STAFF_KEY });
      toast.success(`${shortName(body)} is up to date`);
      onClose();
    },
    onError: (err) => handleError(err, 'The details could not be saved.'),
  });
  const submit = (e: FormEvent) => { e.preventDefault(); if (!save.isPending) save.mutate(); };

  return (
    <Dialog open onOpenChange={open => { if (!open && !save.isPending) onClose(); }}>
      <DialogContent className={`sm:max-w-[520px] max-h-[90vh] overflow-y-auto border shadow-xl ${classes.content}`}>
        <form onSubmit={submit} className="space-y-4">
          <DialogHeader>
            <DialogTitle>{body.name}</DialogTitle>
            <DialogDescription className={classes.muted}>Anyone on VOCHE can look these details up.</DialogDescription>
          </DialogHeader>
          <div className="space-y-2">
            <Label htmlFor="body-description">Description</Label>
            <Textarea id="body-description" value={form.description} onChange={set('description')} maxLength={2000} rows={5} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="body-website">Website</Label>
            <Input id="body-website" type="url" value={form.website} onChange={set('website')} maxLength={255} placeholder="https://" />
          </div>
          <div className="space-y-2">
            <Label htmlFor="body-email">Contact email</Label>
            <Input id="body-email" type="email" required value={form.contact_email} onChange={set('contact_email')} maxLength={255} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="body-country">Country</Label>
            <Input id="body-country" required minLength={2} value={form.country} onChange={set('country')} maxLength={100} />
          </div>
          <DialogFooter className="gap-2">
            <Button type="button" variant="ghost" onClick={onClose} disabled={save.isPending}>Cancel</Button>
            <Button type="submit" disabled={save.isPending}>
              {save.isPending && <Loader2 className="animate-spin" />} Save
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
