import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { Loader2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '../../components/ui/dialog';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { Textarea } from '../../components/ui/textarea';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type Project, type ProjectList, type ProjectStage, type ProjectValues } from '../../services/staffService';
import { useDialogClasses } from '../Admin/adminUtils';
import PickOne from './PickOne';
import PickPeople from './PickPeople';
import { ALL_PROJECT_STAGES, PROJECT_STAGES } from './projectStates';
import { STAFF_KEY } from './staffRoles';

const EVERYONE = 'everyone';

/** Starts a project, or changes one. How it is going has a place of its own on the page. */
export default function ProjectDialog({ project, places = [], startWith = '', onSaved, onClose }: {
  project?: Project; places?: ProjectList['places']; startWith?: string; onSaved: (project: Project) => void; onClose: () => void;
}) {
  const classes = useDialogClasses();
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const placeIds = places.map(p => p.org_id ?? EVERYONE);
  const [place, setPlace] = useState(project ? project.org_id ?? EVERYONE : placeIds.length === 1 ? placeIds[0] : placeIds.includes(startWith) ? startWith : '');
  const [stage, setStage] = useState<ProjectStage>('running');
  const [values, setValues] = useState<ProjectValues>({
    title: project?.title ?? '', details: project?.details ?? '', department_id: project?.department_id ?? null, deadline: project?.deadline ?? '', link: project?.link ?? '',
    leads: project?.people.filter(p => p.leads).map(p => p.staff_id) ?? [], team: project?.people.filter(p => !p.leads).map(p => p.staff_id) ?? [],
  });
  const change = (changes: Partial<ProjectValues>) => setValues(v => ({ ...v, ...changes }));
  const orgId = place === EVERYONE ? null : place;
  const departments = useQuery({ queryKey: [...STAFF_KEY, 'departments'], queryFn: staffService.departments });
  const ofBody = departments.data?.filter(d => d.org_id === orgId) ?? [];
  const people = useQuery({
    queryKey: [...STAFF_KEY, 'project-people', project?.id ?? place], enabled: !!place,
    queryFn: () => staffService.projectPeople(project ? { project_id: project.id } : { org_id: orgId ?? undefined }),
  });

  const save = useMutation({
    mutationFn: () => {
      const all = { ...values, link: values.link.trim(), deadline: values.deadline || null };
      return project ? staffService.editProject(project.id, all) : staffService.addProject({ ...all, org_id: orgId, stage });
    },
    onSuccess: saved => {
      queryClient.setQueryData([...STAFF_KEY, 'project', saved.id], saved);
      for (const list of ['projects', 'tasks', 'calendar', 'me']) queryClient.invalidateQueries({ queryKey: [...STAFF_KEY, list] });
      toast.success(project ? 'The project is up to date' : 'The project is on the list');
      onClose();
      onSaved(saved);
    },
    onError: (err) => handleError(err, 'The project could not be saved.'),
  });
  const missing = !values.title.trim() || !place || values.leads.length === 0;
  const submit = (e: FormEvent) => { e.preventDefault(); if (!missing && !save.isPending) save.mutate(); };
  const choices = people.data ?? [];
  const waiting = !place ? 'Choose the body first' : people.isLoading ? 'Loading…' : undefined;

  return (
    <Dialog open onOpenChange={open => { if (!open && !save.isPending) onClose(); }}>
      <DialogContent className={`sm:max-w-[640px] max-h-[90vh] overflow-y-auto border shadow-xl ${classes.content}`}>
        <form onSubmit={submit} className="space-y-4">
          <DialogHeader>
            <DialogTitle>{project ? 'Change the project' : 'Start a project'}</DialogTitle>
            <DialogDescription className={classes.muted}>
              {place === EVERYONE ? 'Everyone in every body can see it.' : 'Everyone who works for the body can see it, also in the other departments.'} It needs a title and someone who leads it.
            </DialogDescription>
          </DialogHeader>

          {!project && places.length > 1 && (
            <PickOne
              id="project-body" label="For which body" none="Choose a body" value={place} options={places.map(p => ({ id: p.org_id ?? EVERYONE, name: p.body_name ?? 'All bodies together' }))}
              onChange={id => { setPlace(id); change({ department_id: null, leads: [], team: [] }); }}
            />
          )}
          <div className="space-y-2">
            <Label htmlFor="project-title">Title</Label>
            <Input id="project-title" value={values.title} onChange={e => change({ title: e.target.value })} maxLength={200} required autoComplete="off" />
          </div>
          <div className="space-y-2">
            <Label htmlFor="project-details">What it should achieve</Label>
            <Textarea id="project-details" value={values.details} onChange={e => change({ details: e.target.value })} maxLength={5000} rows={3} />
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-2 min-w-0">
              <Label htmlFor="project-deadline">Deadline</Label>
              <Input id="project-deadline" type="date" min="2020-01-01" max="2100-12-31" value={values.deadline ?? ''} onChange={e => change({ deadline: e.target.value })} />
            </div>
            {!project && (
              <PickOne
                id="project-stage" label="How far it is" none={PROJECT_STAGES.running.label} value={stage === 'running' ? '' : stage} onChange={s => setStage((s || 'running') as ProjectStage)}
                options={ALL_PROJECT_STAGES.filter(s => s !== 'running').map(s => ({ id: s, name: PROJECT_STAGES[s].label }))}
              />
            )}
          </div>
          {ofBody.length > 0 && (
            <PickOne
              id="project-department" label="Department" none="None, or several" value={values.department_id ?? ''} onChange={id => change({ department_id: id || null })}
              options={ofBody.map(d => ({ id: d.id, name: d.name }))}
            />
          )}

          <PickPeople
            id="project-leads" label="Who leads it" chosen={values.leads} choices={choices} known={project?.people} waiting={waiting} nobody="Nobody else can lead it"
            onChange={leads => setValues(v => ({ ...v, leads, team: v.team.filter(p => !leads.includes(p)) }))}
            hint="They say how it is going, and can change the project and give its tasks. It can be anyone, whatever their role is."
          />
          <PickPeople
            id="project-team" label="Others who work on it" chosen={values.team} choices={choices.filter(p => !values.leads.includes(p.staff_id))} known={project?.people}
            waiting={waiting} nobody="Nobody else to add" onChange={team => change({ team })}
            hint="They can get tasks of the project, and see its deadline in their calendar."
          />
          <div className="space-y-2">
            <Label htmlFor="project-link">Link</Label>
            <Input id="project-link" type="url" value={values.link} onChange={e => change({ link: e.target.value })} maxLength={500} placeholder="https://" autoComplete="off" aria-describedby="project-link-hint" />
            <p id="project-link-hint" className={`text-sm ${classes.muted}`}>Such as its folder in Google Drive.</p>
          </div>

          <DialogFooter className="gap-2">
            <Button type="button" variant="ghost" onClick={onClose} disabled={save.isPending}>Cancel</Button>
            <Button type="submit" disabled={missing || save.isPending}>{save.isPending && <Loader2 className="animate-spin" />} {project ? 'Save' : 'Start'}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
