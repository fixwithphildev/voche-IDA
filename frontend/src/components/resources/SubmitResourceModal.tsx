import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Link2, Loader2 } from 'lucide-react';
import { toast } from 'sonner';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '../ui/dialog';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '../ui/select';
import { Button } from '../ui/button';
import { FilePicker } from '../ui/FilePicker';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Textarea } from '../ui/textarea';
import { useTheme } from '../../contexts/ThemeContext';
import { useAuthContext } from '../../contexts/AuthContext';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import type { Space } from '../../services/communitySpaceService';
import { resourceService } from '../../services/resourceService';
import { languages, toLanguageCode } from '../../utils/languages';
import { DISEASE_AREAS, RESOURCE_CATEGORIES } from '../../utils/resourceCategories';
import type { Resource, ResourceType } from '../../types/db';

const MB = 1024 * 1024;
// Same limits as the backend (Mouadh's answer Q37)
const FILE_RULES: Record<string, { label: string; max: number }> = {
  'application/pdf': { label: 'PDF', max: 5 * MB },
  'video/mp4': { label: 'MP4 video', max: 20 * MB },
  'video/webm': { label: 'WebM video', max: 20 * MB },
};

const TYPES: { value: ResourceType; label: string; accepts: string }[] = [
  { value: 'document', label: 'Document', accepts: 'application/pdf' },
  { value: 'toolkit', label: 'Toolkit', accepts: 'application/pdf' },
  { value: 'video', label: 'Video', accepts: 'video/mp4,video/webm' },
  { value: 'course', label: 'Course', accepts: 'application/pdf,video/mp4,video/webm' },
];

interface SubmitResourceModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  space?: Space; // share it in this community only
  resource?: Resource; // correct this one
}

const EMPTY = {
  title: '',
  description: '',
  type: 'document' as ResourceType,
  category: '',
  language: 'en',
  url: '',
  tags: '',
  disease_area: '',
  version_note: '',
};

const toForm = (resource: Resource): typeof EMPTY => ({
  title: resource.title,
  description: resource.description,
  type: resource.type,
  category: resource.category,
  language: toLanguageCode(resource.language),
  url: resource.url ?? '',
  tags: resource.tags.join(', '),
  disease_area: resource.disease_area ?? '',
  version_note: resource.version_note ?? '',
});

/** One that is no longer in the list stays a choice for the resource that has it. */
const withOwn = (list: string[], own: string) => (own && !list.includes(own) ? [...list, own] : list);

/**
 * Share an educational resource: a PDF or video file, a link, or both. Or correct one.
 * Those of admins, and of moderators in their community, are published at once; others wait for approval.
 */
export function SubmitResourceModal({ open, onOpenChange, space, resource }: SubmitResourceModalProps) {
  const { theme } = useTheme();
  const isDark = theme === 'dark';
  const { user } = useAuthContext();
  const atOnce = resource ? !!resource.changes_at_once : space ? space.can_moderate : user?.platform_role === 'admin'; // without approval
  const community = resource?.community_name ?? space?.name;
  const { handleError } = useErrorHandler();
  const queryClient = useQueryClient();

  const [form, setForm] = useState(resource ? toForm(resource) : EMPTY);
  const [file, setFile] = useState<File | null>(null);
  const [keepsFile, setKeepsFile] = useState(!!resource?.has_file); // the one it has already
  const kept = !file && keepsFile ? { name: resource?.file_name || 'The file it has', size: resource?.file_size, type: resource?.file_type ?? '' } : null;

  const typeInfo = TYPES.find((t) => t.value === form.type) ?? TYPES[0];
  const set = (field: keyof typeof EMPTY) => (value: string) => setForm((prev) => ({ ...prev, [field]: value }));

  const checkFile = (candidate: { type: string; size?: number | null }): string | null => {
    const rule = FILE_RULES[candidate.type];
    if (!rule || !typeInfo.accepts.split(',').includes(candidate.type)) {
      return form.type === 'video' ? 'Choose an MP4 or WebM video.' : `Choose a ${form.type === 'course' ? 'PDF or video' : 'PDF'} file.`;
    }
    if ((candidate.size ?? 0) > rule.max) {
      const extra = rule.max > 5 * MB ? ' For longer videos, add a YouTube or Vimeo link instead.' : '';
      return `${rule.label} files can be at most ${rule.max / MB} MB.${extra}`;
    }
    return null;
  };
  const current = file ?? kept;
  const fileError = current && checkFile(current);

  const link = form.url.trim();
  const linkError = link && !/^https?:\/\//i.test(link) ? 'The link must start with https://' : null;
  const titleOk = form.title.trim().length >= 5;
  const descriptionOk = form.description.trim().length >= 20;
  const canSend = titleOk && descriptionOk && !!form.category && (!!current || !!link) && !fileError && !linkError;

  const submit = useMutation({
    mutationFn: () => {
      const data = new FormData();
      data.append('title', form.title.trim());
      data.append('description', form.description.trim());
      data.append('type', form.type);
      data.append('category', form.category);
      data.append('language', form.language);
      if (link) data.append('url', link);
      if (form.tags.trim()) data.append('tags', form.tags);
      if (form.disease_area) data.append('disease_area', form.disease_area);
      if (form.version_note.trim()) data.append('version_note', form.version_note.trim());
      if (file) data.append('file', file);
      if (resource) {
        data.append('keep_file', String(!!kept));
        return resourceService.change(resource.resource_id, data);
      }
      if (space) data.append('community_id', space.community_id);
      return resourceService.submit(data);
    },
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: ['resources'] });
      queryClient.invalidateQueries({ queryKey: ['resource', saved.resource_id] });
      queryClient.invalidateQueries({ queryKey: ['community', 'spaces'] }); // how much waits for approval
      if (resource && atOnce) {
        toast.success('Resource changed');
      } else if (saved.approval_status === 'approved') {
        toast.success('Resource published', { description: `It is now in ${community ?? 'the Resources hub'}.` });
      } else {
        toast.success('Resource sent for review', {
          description: `${community ? 'A moderator' : 'An admin'} will check it. We'll notify you when it's published.`,
          duration: 7000,
        });
      }
      setForm(EMPTY);
      setFile(null);
      onOpenChange(false);
    },
    onError: (err) => handleError(err, `Could not ${resource ? 'save' : 'share'} the resource. Please try again.`),
  });

  const fieldClass = isDark ? 'bg-zinc-950 border-input' : 'bg-white border-input';
  const labelClass = isDark ? 'text-zinc-300' : 'text-zinc-700';
  const optionClass = isDark
    ? 'text-white hover:bg-zinc-800 focus:bg-zinc-800 focus:text-white'
    : 'text-zinc-900 hover:bg-zinc-100 focus:bg-zinc-100 focus:text-zinc-900';
  const menuClass = `border opacity-100 ${isDark ? 'bg-zinc-900 border-zinc-800 text-white' : 'bg-white border-zinc-200 text-zinc-950'}`;

  return (
    <Dialog open={open} onOpenChange={(next) => { if (!submit.isPending) onOpenChange(next); }}>
      <DialogContent className={`sm:max-w-[560px] max-h-[90vh] overflow-y-auto border shadow-xl ${
        isDark ? 'bg-zinc-900 text-white border-zinc-800' : 'bg-white text-zinc-950 border-zinc-200'
      }`}>
        <DialogHeader>
          <DialogTitle className={isDark ? 'text-white' : 'text-zinc-950'}>{resource ? 'Change this resource' : `Share a resource${space ? ` in ${space.name}` : ''}`}</DialogTitle>
          <DialogDescription className={isDark ? 'text-zinc-400' : 'text-zinc-500'}>
            {resource
              ? atOnce
                ? `${resource.approval_status === 'approved' ? 'People see your changes at once' : "It isn't published now, and stays that way"}. A new file replaces the old one.`
                : `${community ? 'A moderator' : 'An admin'} checks it again before others see it.${resource.approval_status === 'approved' ? ' Until then it is not in the list.' : ''}`
              : space
              ? `${space.visibility === 'public' ? 'Everyone can see it, on the page of this community.' : 'Only the people in this community can see it.'} ${atOnce ? 'It appears at once.' : 'A moderator checks it first.'}`
              : atOnce
              ? 'As an admin, your resource is published straight away.'
              : 'An admin reviews every resource before it appears in the hub.'}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4 py-2">
          <div className="space-y-2">
            <Label htmlFor="resource-title" className={labelClass}>Title</Label>
            <Input
              id="resource-title"
              value={form.title}
              onChange={(e) => set('title')(e.target.value)}
              maxLength={500}
              placeholder="e.g. Understanding clinical trial phases"
              className={fieldClass}
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="space-y-2">
              <Label htmlFor="resource-type" className={labelClass}>Type</Label>
              <Select value={form.type} onValueChange={set('type')}>
                <SelectTrigger id="resource-type" className={`w-full ${fieldClass}`}><SelectValue /></SelectTrigger>
                <SelectContent className={menuClass}>
                  {TYPES.map((t) => (
                    <SelectItem key={t.value} value={t.value} className={`cursor-pointer ${optionClass}`}>{t.label}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="resource-category" className={labelClass}>Category</Label>
              <Select value={form.category} onValueChange={set('category')}>
                <SelectTrigger id="resource-category" className={`w-full ${fieldClass}`}>
                  <SelectValue placeholder="Choose" />
                </SelectTrigger>
                <SelectContent className={menuClass}>
                  {withOwn(RESOURCE_CATEGORIES, form.category).map((c) => (
                    <SelectItem key={c} value={c} className={`cursor-pointer ${optionClass}`}>{c}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="resource-language" className={labelClass}>Language</Label>
              <Select value={form.language} onValueChange={set('language')}>
                <SelectTrigger id="resource-language" className={`w-full ${fieldClass}`}><SelectValue /></SelectTrigger>
                <SelectContent className={menuClass}>
                  {languages.map((l) => (
                    <SelectItem key={l.code} value={l.code} className={`cursor-pointer ${optionClass}`}>{l.name}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>

          <div className="space-y-2">
            <Label htmlFor="resource-description" className={labelClass}>Description</Label>
            <Textarea
              id="resource-description"
              value={form.description}
              onChange={(e) => set('description')(e.target.value)}
              maxLength={5000}
              rows={4}
              placeholder="What is it about, and who is it for?"
              className={`resize-none ${fieldClass}`}
            />
            {form.description && !descriptionOk && (
              <p className="text-xs text-muted-foreground">At least 20 characters.</p>
            )}
          </div>

          <div className="space-y-2">
            <p className={`text-sm font-medium ${labelClass}`}>File</p>
            <FilePicker
              current={current}
              accept={typeInfo.accepts}
              hint={form.type === 'video'
                ? 'MP4 or WebM, up to 20 MB'
                : form.type === 'course'
                  ? 'PDF up to 5 MB, or MP4/WebM up to 20 MB'
                  : 'PDF, up to 5 MB'}
              error={fileError}
              onChoose={setFile}
              onRemove={() => { setFile(null); if (!file) setKeepsFile(false); }}
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="resource-url" className={`flex items-center gap-1.5 ${labelClass}`}>
              <Link2 size={14} /> Link <span className="font-normal text-muted-foreground">(optional with a file)</span>
            </Label>
            <Input
              id="resource-url"
              type="url"
              value={form.url}
              onChange={(e) => set('url')(e.target.value)}
              placeholder="https://www.youtube.com/watch?v=..."
              className={fieldClass}
            />
            {linkError && <p className="text-xs text-destructive" role="alert">{linkError}</p>}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-2">
              <Label htmlFor="resource-disease" className={labelClass}>
                Disease area <span className="font-normal text-muted-foreground">(optional)</span>
              </Label>
              <Select value={form.disease_area || 'none'} onValueChange={(value) => set('disease_area')(value === 'none' ? '' : value)}>
                <SelectTrigger id="resource-disease" className={`w-full ${fieldClass}`}><SelectValue /></SelectTrigger>
                <SelectContent className={menuClass}>
                  <SelectItem value="none" className={`cursor-pointer ${optionClass}`}>Not about one</SelectItem>
                  {withOwn(DISEASE_AREAS, form.disease_area).map((area) => (
                    <SelectItem key={area} value={area} className={`cursor-pointer ${optionClass}`}>{area}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="resource-version" className={labelClass}>
                Version <span className="font-normal text-muted-foreground">(optional)</span>
              </Label>
              <Input
                id="resource-version"
                value={form.version_note}
                onChange={(e) => set('version_note')(e.target.value)}
                maxLength={300}
                placeholder="e.g. Second edition, June 2026"
                className={fieldClass}
              />
            </div>
          </div>

          <div className="space-y-2">
            <Label htmlFor="resource-tags" className={labelClass}>
              Tags <span className="font-normal text-muted-foreground">(optional, separated by commas)</span>
            </Label>
            <Input
              id="resource-tags"
              value={form.tags}
              onChange={(e) => set('tags')(e.target.value)}
              maxLength={500}
              placeholder="trials, oncology, patients"
              className={fieldClass}
            />
          </div>
        </div>

        <DialogFooter className="gap-2">
          <Button
            type="button"
            variant="outline"
            onClick={() => onOpenChange(false)}
            disabled={submit.isPending}
            className={`cursor-pointer ${isDark ? 'border-zinc-800 hover:bg-zinc-800 text-white' : 'border-zinc-200 hover:bg-zinc-50 text-zinc-900'}`}
          >
            Cancel
          </Button>
          <Button
            type="button"
            onClick={() => submit.mutate()}
            disabled={!canSend || submit.isPending}
            className="gap-2 cursor-pointer"
          >
            {submit.isPending && <Loader2 size={16} className="animate-spin" />}
            {submit.isPending ? 'Sending...' : !atOnce ? 'Send for review' : resource ? 'Save' : 'Publish'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export default SubmitResourceModal;
