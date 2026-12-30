import type { ChangeEvent } from 'react';
import { Calendar, Building, AlignLeft, Type, Clock, MapPin, Link2, Globe, Mic, Plus, X } from 'lucide-react';
import { Button } from '../ui/button';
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
import { today } from '../../utils/days';
import { languages } from '../../utils/languages';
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
    speakers: { name: string; about: string }[];
    language: string;
    places: string; // empty: no limit
    lastDay: string; // to register. Empty: until it starts
}

const MOST_SPEAKERS = 20; // like the server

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
    speakers: [],
    language: '',
    places: '',
    lastDay: '',
};

const linkError = ({ format, link }: EventForm) =>
    format === 'online' && link.trim() && !/^https?:\/\//i.test(link.trim()) ? 'The link must start with https://' : null;

const speakerOk = ({ name, about }: EventForm['speakers'][number]) => name.trim().length >= 2 || (!name.trim() && !about.trim());
const placesOk = (places: string) => !places || (/^\d+$/.test(places) && Number(places) >= 1 && Number(places) <= 100000);
const lastDayOk = ({ date, lastDay }: EventForm) => !lastDay || !date || lastDay <= date;

/** Everything is filled in. A past event stays in the past, and nobody needs to know where to join it. */
export function eventReady(form: EventForm, past: boolean): boolean {
    const placeOk = form.format === 'online' ? past || (!!form.link.trim() && !linkError(form)) : form.location.trim().length > 1;
    return form.title.trim().length >= 5
        && form.organizer.trim().length >= 2
        && !!form.date && (past ? form.date <= today() : form.date >= today())
        && !!form.time
        && placeOk
        && form.description.trim().length >= 20
        && form.speakers.every(speakerOk)
        && (past || (placesOk(form.places) && lastDayOk(form)));
}

/** The way the server wants it. Nobody registers for a past event, so its places stay as they are. */
export const eventToSend = (form: EventForm, past: boolean): EventSuggestion => ({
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
    speakers: form.speakers.filter(({ name }) => name.trim()).map(({ name, about }) => ({ name: name.trim(), about: about.trim() || null })),
    language: form.language || null,
    ...(!past && { max_participants: form.places ? Number(form.places) : null, last_day_to_register: form.lastDay || null }),
});

interface EventFieldsProps {
    value: EventForm;
    onChange: (value: EventForm) => void;
    past: boolean; // it is over: no need to know where to join
    minDate?: string;
    maxDate?: string;
    timezones?: string[]; // to choose from. Without them it is the time where the person is
    isNew?: boolean;
}

/** What someone fills in about an event, to suggest one or to correct one. */
export function EventFields({ value, onChange, past, minDate, maxDate, timezones, isNew = false }: EventFieldsProps) {
    const { theme } = useTheme();
    const isDark = theme === 'dark';
    const set = (field: keyof EventForm) => (next: string) => onChange({ ...value, [field]: next });
    const setSpeakers = (speakers: EventForm['speakers']) => onChange({ ...value, speakers });
    const setSpeaker = (index: number, part: 'name' | 'about') => (e: ChangeEvent<HTMLInputElement>) =>
        setSpeakers(value.speakers.map((speaker, i) => (i === index ? { ...speaker, [part]: e.target.value } : speaker)));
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
            <fieldset className="space-y-2">
                <legend className={`mb-2 text-sm font-medium ${labelClass}`}><Mic size={14} aria-hidden="true" /> Speakers (optional)</legend>
                {value.speakers.map((speaker, index) => (
                    <div key={index} className="flex items-start gap-2">
                        <div className="grid min-w-0 flex-1 grid-cols-1 gap-2 min-[400px]:grid-cols-2">
                            <Input
                                aria-label={`Name of speaker ${index + 1}`}
                                value={speaker.name}
                                onChange={setSpeaker(index, 'name')}
                                maxLength={120}
                                placeholder="Name"
                                className={fieldClass}
                                autoFocus={!speaker.name && !speaker.about}
                            />
                            <Input
                                aria-label={`Role or organisation of speaker ${index + 1}`}
                                value={speaker.about}
                                onChange={setSpeaker(index, 'about')}
                                maxLength={200}
                                placeholder="Role or organisation"
                                className={fieldClass}
                            />
                        </div>
                        <Button
                            type="button" variant="ghost" size="icon" className="shrink-0 cursor-pointer" aria-label={`Remove speaker ${index + 1}`}
                            onClick={() => setSpeakers(value.speakers.filter((_, i) => i !== index))}
                        >
                            <X size={16} />
                        </Button>
                    </div>
                ))}
                {!value.speakers.every(speakerOk) && <p className="text-xs text-destructive" role="status">Every speaker needs a name.</p>}
                {value.speakers.length < MOST_SPEAKERS && (
                    <Button
                        type="button" variant="outline" size="sm" className="cursor-pointer gap-1.5"
                        onClick={() => setSpeakers([...value.speakers, { name: '', about: '' }])}
                    >
                        <Plus size={14} /> Add a speaker
                    </Button>
                )}
            </fieldset>
            <div className={`grid grid-cols-1 gap-4 ${past ? '' : 'sm:grid-cols-3'}`}>
                <div className="space-y-2">
                    <Label htmlFor="event-language" className={labelClass}>Language</Label>
                    <Select value={value.language || 'none'} onValueChange={next => set('language')(next === 'none' ? '' : next)}>
                        <SelectTrigger id="event-language" className={`w-full ${fieldClass}`}><SelectValue /></SelectTrigger>
                        <SelectContent className={menuClass}>
                            {[{ code: 'none', name: 'Not said' }, ...languages].map(({ code, name }) => (
                                <SelectItem key={code} value={code} className={`cursor-pointer ${optionClass}`}>{name}</SelectItem>
                            ))}
                        </SelectContent>
                    </Select>
                </div>
                {!past && (
                    <>
                        <div className="space-y-2">
                            <Label htmlFor="places" className={labelClass}>Places</Label>
                            <Input
                                id="places"
                                inputMode="numeric"
                                value={value.places}
                                onChange={(e) => set('places')(e.target.value.trim())}
                                maxLength={6}
                                placeholder="No limit"
                                aria-invalid={!placesOk(value.places)}
                                className={fieldClass}
                            />
                            {!placesOk(value.places) && <p className="text-xs text-destructive" role="alert">A number from 1 to 100000.</p>}
                        </div>
                        <div className="space-y-2">
                            <Label htmlFor="last-day" className={labelClass}>Register until</Label>
                            <Input
                                id="last-day"
                                type="date"
                                min={isNew ? today() : undefined}
                                max={value.date || undefined}
                                value={value.lastDay}
                                onChange={(e) => set('lastDay')(e.target.value)}
                                aria-invalid={!lastDayOk(value)}
                                aria-describedby="last-day-help"
                                className={fieldClass}
                            />
                            <p id="last-day-help" className={`text-xs ${lastDayOk(value) ? 'text-muted-foreground' : 'text-destructive'}`}>
                                {lastDayOk(value) ? 'Empty: until it starts.' : 'Not after the event.'}
                            </p>
                        </div>
                    </>
                )}
            </div>
        </>
    );
}
