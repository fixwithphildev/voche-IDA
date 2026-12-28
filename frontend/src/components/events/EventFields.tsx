import { Calendar, Building, AlignLeft, Type, Clock, MapPin, Link2, Globe } from 'lucide-react';
import {
    Select,
    SelectContent,
    SelectItem,
    SelectTrigger,
    SelectValue,
} from '../ui/select';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Textarea } from '../ui/textarea';
import { useTheme } from '../../contexts/ThemeContext';
import { today } from '../../utils/events';
import type { EventSuggestion, EventType } from '../../types/db';

const EVENT_TYPES: { value: EventType; label: string }[] = [
    { value: 'webinar', label: 'Webinar' },
    { value: 'conference', label: 'Conference' },
    { value: 'training', label: 'Training' },
    { value: 'roundtable', label: 'Roundtable' },
];

export interface EventForm {
    title: string;
    type: EventType;
    organizer: string;
    date: string;
    time: string;
    timezone: string;
    format: 'online' | 'in_person';
    link: string;
    location: string;
    description: string;
}

export const myTimezone = () => Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';

export const EMPTY_EVENT: EventForm = {
    title: '',
    type: 'webinar',
    organizer: '',
    date: '',
    time: '',
    timezone: myTimezone(),
    format: 'online',
    link: '',
    location: '',
    description: '',
};

const linkError = ({ format, link }: EventForm) =>
    format === 'online' && link.trim() && !/^https?:\/\//i.test(link.trim()) ? 'The link must start with https://' : null;

/** Everything is filled in. A past event stays in the past, and nobody needs to know where to join it. */
export function eventReady(form: EventForm, past: boolean): boolean {
    const placeOk = form.format === 'online' ? past || (!!form.link.trim() && !linkError(form)) : form.location.trim().length > 1;
    return form.title.trim().length >= 5
        && form.organizer.trim().length >= 2
        && !!form.date && (past ? form.date <= today() : form.date >= today())
        && !!form.time
        && placeOk
        && form.description.trim().length >= 20;
}

/** The way the server wants it. */
export const eventToSend = (form: EventForm): EventSuggestion => ({
    title: form.title.trim(),
    type: form.type,
    organizer: form.organizer.trim(),
    event_date: form.date,
    event_time: form.time,
    timezone: form.timezone,
    description: form.description.trim(),
    ...(form.format === 'online'
        ? { virtual_link: form.link.trim() || undefined, location: 'Online' }
        : { location: form.location.trim() }),
});

interface EventFieldsProps {
    value: EventForm;
    onChange: (value: EventForm) => void;
    past: boolean; // it is over: no need to know where to join
    minDate?: string;
    maxDate?: string;
    timezones?: string[]; // to choose from. Without them it is the time where the person is
}

/** What someone fills in about an event, to suggest one or to correct one. */
export function EventFields({ value, onChange, past, minDate, maxDate, timezones }: EventFieldsProps) {
    const { theme } = useTheme();
    const isDark = theme === 'dark';
    const set = (field: keyof EventForm) => (next: string) => onChange({ ...value, [field]: next });
    const error = linkError(value);

    const labelClass = `flex items-center gap-2 ${!isDark ? 'text-zinc-700' : 'text-zinc-300'}`;
    const fieldClass = 'bg-muted/30 focus-visible:bg-background';
    const menuClass = `border opacity-100 ${!isDark ? 'bg-white border-zinc-200 text-zinc-950' : 'bg-zinc-900 border-zinc-800 text-white'}`;
    const optionClass = !isDark
        ? 'text-zinc-900 hover:bg-zinc-100 focus:bg-zinc-100 focus:text-zinc-900'
        : 'text-white hover:bg-zinc-800 focus:bg-zinc-800 focus:text-white';

    return (
        <>
            <div className="space-y-2">
                <Label htmlFor="title" className={labelClass}>
                    <Type size={14} /> Event Title
                </Label>
                <Input
                    id="title"
                    value={value.title}
                    onChange={(e) => set('title')(e.target.value)}
                    maxLength={500}
                    placeholder="e.g. Annual Global Health Summit"
                    className={fieldClass}
                />
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="space-y-2">
                    <Label htmlFor="event-type" className={labelClass}>Type</Label>
                    <Select value={value.type} onValueChange={set('type')}>
                        <SelectTrigger id="event-type" className={`w-full ${fieldClass}`}><SelectValue /></SelectTrigger>
                        <SelectContent className={menuClass}>
                            {EVENT_TYPES.map(t => (
                                <SelectItem key={t.value} value={t.value} className={`cursor-pointer ${optionClass}`}>{t.label}</SelectItem>
                            ))}
                        </SelectContent>
                    </Select>
                </div>
                <div className="space-y-2">
                    <Label htmlFor="organizer" className={labelClass}>
                        <Building size={14} /> Organizer
                    </Label>
                    <Input
                        id="organizer"
                        value={value.organizer}
                        onChange={(e) => set('organizer')(e.target.value)}
                        maxLength={255}
                        placeholder="Organization name"
                        className={fieldClass}
                    />
                </div>
            </div>
            <div className="grid grid-cols-1 min-[400px]:grid-cols-2 gap-4">
                <div className="space-y-2">
                    <Label htmlFor="date" className={labelClass}>
                        <Calendar size={14} /> Date
                    </Label>
                    <Input
                        id="date"
                        type="date"
                        min={minDate}
                        max={maxDate}
                        value={value.date}
                        onChange={(e) => set('date')(e.target.value)}
                        className={fieldClass}
                    />
                </div>
                <div className="space-y-2">
                    <Label htmlFor="time" className={labelClass}>
                        <Clock size={14} /> Time
                    </Label>
                    <Input
                        id="time"
                        type="time"
                        value={value.time}
                        onChange={(e) => set('time')(e.target.value)}
                        className={fieldClass}
                    />
                </div>
            </div>
            {timezones && (
                <div className="space-y-2">
                    <Label htmlFor="timezone" className={labelClass}>
                        <Globe size={14} /> This is the time in
                    </Label>
                    <Select value={value.timezone} onValueChange={set('timezone')}>
                        <SelectTrigger id="timezone" className={`w-full ${fieldClass}`}><SelectValue /></SelectTrigger>
                        <SelectContent className={menuClass}>
                            {timezones.map(zone => (
                                <SelectItem key={zone} value={zone} className={`cursor-pointer ${optionClass}`}>{zone.replace(/_/g, ' ')}</SelectItem>
                            ))}
                        </SelectContent>
                    </Select>
                </div>
            )}
            <div className="space-y-2">
                <span className={labelClass}>Where</span>
                <div className="grid grid-cols-2 gap-2" role="radiogroup" aria-label="Where the event takes place">
                    {(['online', 'in_person'] as const).map(format => (
                        <button
                            key={format}
                            type="button"
                            role="radio"
                            aria-checked={value.format === format}
                            onClick={() => set('format')(format)}
                            className={`rounded-lg border px-3 py-2 text-sm font-medium transition-colors cursor-pointer ${
                                value.format === format
                                    ? 'border-primary-color bg-primary-color/10 text-primary-color'
                                    : 'border-border hover:bg-muted/50'
                            }`}
                        >
                            {format === 'online' ? 'Online' : 'In person'}
                        </button>
                    ))}
                </div>
                {value.format === 'online' ? !past && (
                    <div className="space-y-1">
                        <Label htmlFor="link" className="sr-only">Online link</Label>
                        <div className="relative">
                            <Link2 size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
                            <Input
                                id="link"
                                type="url"
                                value={value.link}
                                onChange={(e) => set('link')(e.target.value)}
                                placeholder="https://..."
                                className={`pl-9 ${fieldClass}`}
                            />
                        </div>
                        {error && <p className="text-xs text-destructive" role="alert">{error}</p>}
                    </div>
                ) : (
                    <div className="relative">
                        <Label htmlFor="location" className="sr-only">Location</Label>
                        <MapPin size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
                        <Input
                            id="location"
                            value={value.location}
                            onChange={(e) => set('location')(e.target.value)}
                            maxLength={255}
                            placeholder="City, venue"
                            className={`pl-9 ${fieldClass}`}
                        />
                    </div>
                )}
            </div>
            <div className="space-y-2">
                <Label htmlFor="description" className={labelClass}>
                    <AlignLeft size={14} /> Description
                </Label>
                <Textarea
                    id="description"
                    value={value.description}
                    onChange={(e) => set('description')(e.target.value)}
                    maxLength={5000}
                    placeholder="What is the event about, and who is it for?"
                    className={`resize-none min-h-[100px] ${fieldClass}`}
                />
                {value.description && value.description.trim().length < 20 && (
                    <p className="text-xs text-muted-foreground">At least 20 characters.</p>
                )}
            </div>
        </>
    );
}
