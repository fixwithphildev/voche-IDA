import { HandHeart, Handshake, Heart, Lightbulb, type LucideIcon } from 'lucide-react';
import type { Reaction } from '../../types/db';

/** In the order of the menu. The server has the same list: backend/app/schemas/community.py. */
export const REACTIONS: { id: Reaction; name: string; Icon: LucideIcon }[] = [
  { id: 'like', name: 'Like', Icon: Heart },
  { id: 'helpful', name: 'Helpful', Icon: Lightbulb },
  { id: 'support', name: 'Support', Icon: HandHeart },
  { id: 'thanks', name: 'Thanks', Icon: Handshake },
];
