import { useId, useState } from 'react';
import { Star } from 'lucide-react';

interface StarRatingProps {
  value: number;
  onChange: (value: number) => void;
  /** The id of the heading or label above the stars. */
  labelledBy: string;
  size?: number;
}

/** Choose 1 to 5 stars: with the mouse, or with Tab and the arrow keys. */
export function StarRating({ value, onChange, labelledBy, size = 28 }: StarRatingProps) {
  const name = useId();
  const [hovered, setHovered] = useState(0);
  return (
    <div role="radiogroup" aria-labelledby={labelledBy} className="flex gap-1">
      {[1, 2, 3, 4, 5].map(star => (
        <label
          key={star}
          onMouseEnter={() => setHovered(star)}
          onMouseLeave={() => setHovered(0)}
          className="relative p-1 cursor-pointer rounded-md hover:bg-muted transition-colors"
        >
          <input
            type="radio" name={name} value={star} checked={value === star} onChange={() => onChange(star)}
            aria-label={`${star} out of 5`} className="sr-only"
          />
          <Star
            size={size}
            aria-hidden="true"
            className={star <= (hovered || value) ? 'fill-amber-400 text-amber-600 dark:text-amber-400' : 'text-muted-foreground'}
          />
        </label>
      ))}
    </div>
  );
}
