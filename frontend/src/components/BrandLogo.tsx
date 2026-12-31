import fullColour from '../assets/brand/voche-logo-fullcolour.svg';
import reversedLogo from '../assets/brand/voche-logo-reversed.svg';
import { useTheme } from '../contexts/ThemeContext';
import { cn } from '../lib/utils';

interface BrandLogoProps {
  /** Always use the reversed logo, for dark or blue surfaces. */
  reversed?: boolean;
  className?: string;
}

/** The VOCHE wordmark, never narrower than the 120px brand minimum. */
export function BrandLogo({ reversed, className }: BrandLogoProps) {
  const { theme } = useTheme();
  return (
    <img
      src={reversed || theme === 'dark' ? reversedLogo : fullColour}
      alt="VOCHE"
      width={132}
      height={35}
      className={cn('w-[132px] h-auto shrink-0', className)}
    />
  );
}
