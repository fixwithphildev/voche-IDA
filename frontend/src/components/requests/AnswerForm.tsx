import { useRef, useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Loader2, Paperclip, Send } from 'lucide-react';
import { toast } from 'sonner';
import { ChosenFiles } from '../files/ChosenFiles';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Textarea } from '../ui/textarea';
import { requestService } from '../../services/requestService';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { MAX_FILES, PDF_AND_PICTURES, withChosen } from '../../utils/attachments';

const PITCH_MIN = 20;
const PITCH_MAX = 5000;

/** Answer a Request: what you can bring, when you're available, and up to 3 files. */
export function AnswerForm({ requestId, offering }: { requestId: string; offering: boolean }) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const fileInput = useRef<HTMLInputElement>(null);
  const [pitch, setPitch] = useState('');
  const [availability, setAvailability] = useState('');
  const [files, setFiles] = useState<File[]>([]);
  const [preparing, setPreparing] = useState(false);

  const send = useMutation({
    mutationFn: () => requestService.answer(requestId, { pitch_text: pitch.trim(), availability, files }),
    onSuccess: () => {
      toast.success('Your answer was sent', { description: 'The author will see it and can choose you.' });
      queryClient.invalidateQueries({ queryKey: ['requests'] });
    },
    onError: (error) => handleError(error, 'Your answer could not be sent.'),
  });

  const addFiles = async (input: HTMLInputElement) => {
    const chosen = Array.from(input.files ?? []);
    input.value = '';
    setPreparing(true);
    setFiles(await withChosen(files, chosen, PDF_AND_PICTURES));
    setPreparing(false);
  };

  const length = pitch.trim().length;
  const valid = length >= PITCH_MIN && length <= PITCH_MAX && !preparing;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (valid && !send.isPending) send.mutate();
  };

  return (
    <form onSubmit={submit} className="space-y-4">
      <div className="space-y-2">
        <Label htmlFor="answer-pitch">{offering ? 'Why you would like to take part' : 'What you can bring'}</Label>
        <Textarea
          id="answer-pitch"
          rows={6}
          maxLength={PITCH_MAX}
          value={pitch}
          onChange={e => setPitch(e.target.value)}
          placeholder={offering
            ? 'Tell the author about yourself and why this would help you.'
            : 'Your experience, why you fit, and anything the author should know.'}
          aria-describedby="answer-pitch-help"
          required
        />
        <p id="answer-pitch-help" className="text-xs text-muted-foreground">
          {length < PITCH_MIN ? `At least ${PITCH_MIN} characters (${length} so far).` : `${length} of ${PITCH_MAX} characters.`}
          {' '}Don't share medical records or contact details here.
        </p>
      </div>

      <div className="space-y-2">
        <Label htmlFor="answer-availability">When you're available <span className="text-muted-foreground font-normal">(optional)</span></Label>
        <Input
          id="answer-availability"
          maxLength={1000}
          value={availability}
          onChange={e => setAvailability(e.target.value)}
          placeholder="For example: weekday mornings, from March"
        />
      </div>

      <div className="space-y-2">
        <span className="text-sm font-medium">Files <span className="text-muted-foreground font-normal">(optional, up to 3: PDF or image, 5 MB each)</span></span>
        <ChosenFiles files={files} onChange={setFiles} />
        <input
          ref={fileInput}
          id="answer-files"
          type="file"
          multiple
          accept={PDF_AND_PICTURES}
          className="sr-only"
          onChange={e => addFiles(e.target)}
        />
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="cursor-pointer"
          disabled={preparing || files.length >= MAX_FILES}
          onClick={() => fileInput.current?.click()}
        >
          {preparing ? <Loader2 className="animate-spin" /> : <Paperclip />} Attach files
        </Button>
      </div>

      <Button type="submit" className="w-full cursor-pointer" disabled={!valid || send.isPending}>
        {send.isPending ? <><Loader2 className="animate-spin" /> Sending…</> : <><Send /> Send my answer</>}
      </Button>
    </form>
  );
}
