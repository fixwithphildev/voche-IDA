import logo from '../../assets/voche-logo.svg';
import logoReversed from '../../assets/voche-logo-reversed.svg';
import { cn } from '../../lib/utils';

interface VocheLogoProps {
  /** The background is dark in light mode too, like the sign-in panel. */
  onDark?: boolean;
  /** Set the width only, at least 120px (brand guidelines). No shadow, tilt or other colours. */
  className?: string;
}

/** The VOCHE logo: full colour on light backgrounds, white letters on dark ones. */
export function VocheLogo({ onDark = false, className = 'w-36' }: VocheLogoProps) {
  const size = { width: 591, height: 158 };
  if (onDark) return <img src={logoReversed} alt="VOCHE" {...size} className={cn('h-auto', className)} />;
  return (
    <>
      <img src={logo} alt="VOCHE" {...size} className={cn('h-auto dark:hidden', className)} />
      <img src={logoReversed} alt="VOCHE" {...size} className={cn('h-auto hidden dark:block', className)} />
    </>
  );
}
