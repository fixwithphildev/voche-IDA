import * as React from 'react';
import { ChevronDown } from 'lucide-react';
import { cn } from '../../lib/utils';

/** The phone's or browser's own list. For long lists, as countries: typing the first letters jumps to one. */
export const NativeSelect = React.forwardRef<HTMLSelectElement, React.SelectHTMLAttributes<HTMLSelectElement>>(
  ({ className, children, ...props }, ref) => (
    <span className={cn('relative block', className)}>
      <select
        ref={ref}
        className="h-11 w-full cursor-pointer appearance-none truncate rounded-lg border border-input bg-card py-2 pl-3 pr-9 text-sm text-card-foreground focus:outline-none focus:ring-[3px] focus:ring-ring focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
        {...props}
      >
        {children}
      </select>
      <ChevronDown className="pointer-events-none absolute right-3 top-3.5 h-4 w-4 opacity-50" aria-hidden="true" />
    </span>
  ),
);
NativeSelect.displayName = 'NativeSelect';
