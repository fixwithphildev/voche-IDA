import { BookOpen, FlaskConical, Globe, HeartPulse, MessagesSquare, type LucideIcon } from 'lucide-react';
import { cn } from '../../lib/utils';

const ROOMS: { x: number; y: number; w: number; colour: string; icon: LucideIcon }[] = [
  { x: 88, y: 104, w: 92, colour: 'fill-brand-coral', icon: HeartPulse },
  { x: 194, y: 104, w: 92, colour: 'fill-brand-lilac', icon: MessagesSquare },
  { x: 300, y: 104, w: 92, colour: 'fill-brand-aqua', icon: FlaskConical },
  { x: 88, y: 196, w: 62, colour: 'fill-brand-tint', icon: Globe },
  { x: 330, y: 196, w: 62, colour: 'fill-brand-coral', icon: BookOpen },
];

/** The ring of the logo: coral, aqua and lilac. */
function Ring({ r, width, className }: { r: number; width: number; className?: string }) {
  const arc = { fill: 'none', strokeWidth: width, pathLength: 360, strokeDasharray: '106 254', r };
  return (
    <g className={className}>
      <circle {...arc} className="stroke-brand-coral" transform="rotate(-83)" />
      <circle {...arc} className="stroke-brand-aqua" transform="rotate(37)" />
      <circle {...arc} className="stroke-brand-lilac" transform="rotate(157)" />
    </g>
  );
}

/** Someone drawn like the people in the logo. */
const Person = () => <><circle cy={-61} r={11} /><path d="M-16 0 V-28 A16 16 0 0 1 16 -28 V0 Z" /></>;

/** What someone says, above their head. */
const Voice = () => (
  <g transform="translate(0 -80)">
    <path d="M-20 -40 H20 A9 9 0 0 1 29 -31 V-19 A9 9 0 0 1 20 -10 H6 L0 0 L-6 -10 H-20 A9 9 0 0 1 -29 -19 V-31 A9 9 0 0 1 -20 -40 Z" />
    {[-12, 0, 12].map(x => <circle key={x} cx={x} cy={-25} r={3} className="fill-brand-ink" />)}
  </g>
);

/** What VOCHE means, as a picture for dark panels: different people, each with a voice, come in through one door to many rooms. */
export function OneDoorPicture({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 480 420" role="img" aria-label="Different people go through one open door into a house with many rooms, one for each health community." className={cn('h-auto overflow-visible', className)}>
      <g transform="translate(240 206)"><Ring r={212} width={26} className="opacity-25" /></g>
      {/* The house, with the ring of VOCHE on it */}
      <path d="M58 92 L240 22 L422 92 Z" className="fill-brand-blue stroke-brand-blue" strokeWidth={16} strokeLinejoin="round" />
      <rect x={72} y={90} width={336} height={250} className="fill-zinc-700" />
      <g transform="translate(240 60)"><circle r={19} fill="#fff" /><Ring r={11} width={5} /></g>
      {ROOMS.map(({ x, y, w, colour, icon: Icon }) => (
        <g key={`${x} ${y}`}>
          <rect x={x} y={y} width={w} height={78} rx={10} className={colour} />
          <Icon x={x + w / 2 - 18} y={y + 21} width={36} height={36} className="text-brand-ink" strokeWidth={1.75} aria-hidden="true" />
        </g>
      ))}
      {/* The open door, and the light that comes out of it */}
      <path d="M198 340 H282 L346 420 H134 Z" fill="#fff" opacity={0.18} />
      <rect x={198} y={200} width={84} height={140} fill="#fff" />
      <path d="M198 200 L166 213 V355 L198 340 Z" className="fill-brand-blue" />
      <circle cx={173} cy={284} r={3.5} fill="#fff" />
      <g transform="translate(240 340) scale(0.9)" className="fill-brand-blue"><Person /></g>
      {/* On the way in: a health worker and someone in a wheelchair are among them */}
      <g transform="translate(52 406)" className="fill-brand-coral"><Person /><Voice /></g>
      <g transform="translate(112 414)">
        <g className="fill-brand-aqua">
          <circle cx={-2} cy={-58} r={11} />
          <path d="M-17 -12 V-27 A15 15 0 0 1 13 -27 V-20 H22 A6 6 0 0 1 28 -14 V0 H18 V-10 Z" />
        </g>
        <circle cx={-4} cy={-14} r={14} className="fill-none stroke-white" strokeWidth={4} />
      </g>
      <g transform="translate(364 414)" fill="#fff"><Person /><path d="M0 -29 V-13 M-8 -21 H8" className="stroke-brand-blue" strokeWidth={5} /></g>
      <g transform="translate(428 406)" className="fill-brand-lilac"><Person /><Voice /></g>
    </svg>
  );
}
