import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { AlertTriangle, FolderKanban, Plus, Search } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Checkbox } from '../../components/ui/checkbox';
import { Input } from '../../components/ui/input';
import { staffService, type StaffMe } from '../../services/staffService';
import { EmptyState, LoadingCards } from '../Admin/AdminParts';
import PickOne from './PickOne';
import ProjectDialog from './ProjectDialog';
import ProjectPage from './ProjectPage';
import ProjectRows from './ProjectRows';
import { inGroups } from './projectStates';
import { shortName, STAFF_KEY } from './staffRoles';

/** The projects of my bodies: who leads each one, until when, and whether it goes well. */
export default function StaffProjects({ me }: { me: StaffMe }) {
  const [params, setParams] = useSearchParams();
  const [adding, setAdding] = useState(false);
  const [search, setSearch] = useState('');
  const [bodyId, setBodyId] = useState('');
  const [department, setDepartment] = useState('');
  const [onlyMine, setOnlyMine] = useState(false);
  const list = useQuery({ queryKey: [...STAFF_KEY, 'projects'], queryFn: staffService.projects, staleTime: 0 });

  const inBody = useMemo(() => (list.data?.projects ?? []).filter(p => !bodyId || (p.org_id ?? 'everyone') === bodyId), [list.data, bodyId]);
  const severalBodies = me.bodies.length > 1;
  const departments = useMemo(() => {
    const names = new Map(inBody.filter(p => p.department_id).map(p => [p.department_id!, severalBodies && !bodyId ? `${p.department_name} (${p.body_name})` : p.department_name!]));
    return [...names].map(([id, name]) => ({ id, name })).sort((a, b) => a.name.localeCompare(b.name));
  }, [inBody, bodyId, severalBodies]);
  const shown = useMemo(() => {
    const words = search.trim().toLowerCase();
    return inBody.filter(p => (!department || p.department_id === department) && (!onlyMine || p.is_mine)
      && (!words || [p.title, p.details, ...p.people.map(person => person.full_name)].some(text => text?.toLowerCase().includes(words))));
  }, [inBody, department, onlyMine, search]);

  const go = (project?: string) => {
    setParams({ tab: 'projects', ...(project && { project }) });
    window.scrollTo({ top: 0 });
  };
  const projectId = params.get('project');
  if (projectId) return <ProjectPage key={projectId} id={projectId} onBack={() => go()} />;
  if (list.isLoading) return <LoadingCards />;
  if (!list.data) return <EmptyState icon={<AlertTriangle size={22} />} title="Could not load the projects" text="Check your connection and try again." />;

  const { projects, places } = list.data;
  const add = places.length > 0 && <Button className="w-full sm:w-auto" onClick={() => setAdding(true)}><Plus /> Start a project</Button>;
  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-muted-foreground max-w-2xl">Who leads each project, until when, and whether it goes well. What needs help comes first.</p>
        {add}
      </div>

      {projects.length === 0 ? (
        <EmptyState
          icon={<FolderKanban size={22} />} title="No projects yet"
          text={places.length > 0 ? 'Start one, and choose who leads it. They say how it is going, and everyone in the body can follow it.' : 'The admins, editors and leads of your body start them.'}
        />
      ) : (
        <>
          <div className="flex flex-wrap items-end gap-3">
            <div className="relative w-full sm:w-72">
              <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" aria-hidden />
              <Input value={search} onChange={e => setSearch(e.target.value)} placeholder="Search by title or person" aria-label="Search the projects" className="pl-9" />
            </div>
            {severalBodies && (
              <div className="w-full sm:w-52">
                <PickOne
                  id="projects-body" label="Body" none="All bodies" value={bodyId} onChange={id => { setBodyId(id); setDepartment(''); }}
                  options={[...me.bodies.map(b => ({ id: b.org_id, name: shortName(b) })), ...(projects.some(p => !p.org_id) ? [{ id: 'everyone', name: 'Of all bodies together' }] : [])]}
                />
              </div>
            )}
            {departments.length > 1 && (
              <div className="w-full sm:w-52">
                <PickOne id="projects-department" label="Department" none="All departments" value={department} onChange={setDepartment} options={departments} />
              </div>
            )}
            <label className="flex items-center gap-2.5 text-sm cursor-pointer min-h-9">
              <Checkbox checked={onlyMine} onCheckedChange={on => setOnlyMine(on === true)} /> Only those I work on
            </label>
          </div>
          {shown.length === 0 && <EmptyState icon={<Search size={22} />} title="No projects found" text="Try other words, or take the filters away." />}
          <div className="space-y-8">
            {inGroups(shown).map(group => {
              const title = <>{group.title} <span className="font-normal text-muted-foreground">({group.list.length})</span></>;
              const rows = <ProjectRows projects={group.list} severalBodies={severalBodies} onOpen={go} />;
              return group.closed ? (
                <details key={group.id} className="space-y-3">
                  <summary className="cursor-pointer text-lg font-semibold w-fit">{title}</summary>
                  {rows}
                </details>
              ) : <div key={group.id} className="space-y-3"><h2 className="text-lg font-semibold">{title}</h2>{rows}</div>;
            })}
          </div>
        </>
      )}
      {adding && <ProjectDialog places={places} startWith={bodyId} onSaved={p => go(p.id)} onClose={() => setAdding(false)} />}
    </section>
  );
}
