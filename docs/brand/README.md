# VOCHE brand assets

From the VOCHE logo package (Infectious Disease Alliance, December 2026).

| File | Use |
|---|---|
| `frontend/src/assets/voche-logo.svg` | Header and pages on light backgrounds |
| `frontend/src/assets/voche-logo-reversed.svg` | Dark mode and blue backgrounds |
| `frontend/public/favicon.ico`, `voche-symbol.svg` | Browser tab |
| `frontend/public/apple-touch-icon.png` | Home screen of a phone |
| `frontend/public/voche-link-preview.png` | Link previews |
| `docs/brand/VOCHE_Brand_Guidelines.png` | Colours, typography, clear space, minimum sizes |

In pages use `components/ui/VocheLogo.tsx`: it picks the right file for light mode, dark mode and dark panels.

Colours: electric blue `#0096FF`, coral `#EE6A4C`, teal `#12A39A`, PHCC purple `#6332B5`
(reversed ring tints: teal `#3FD3C6`, lilac `#B79BF0`).
Fonts in the guidelines: Montserrat ExtraBold for the wordmark and headings, Inter Medium for the tagline and body text.
The site uses Inter for headings too, as the VOCHE theme document says.
Logo at least 120 px wide on screen; keep clear space of half the speech-bubble O on every side.
Don't stretch, rotate, recolour or add effects to the logo.

Electric blue on white is about 3:1 contrast, below WCAG AA for normal text, so text links and
button fills use a darker blue from the same hue; `#0096FF` stays for the logo and large accents.
