import { createContext, useContext, useState, useEffect } from 'react';
import type { ReactNode } from 'react';
import { textColorOn } from '../utils/themeUtils';

type Theme = 'light' | 'dark';

export interface ThemeColors {
  primary: string;
  secondary: string;
  accent: string;
}

export interface ThemeContextType {
  theme: Theme;
  toggleTheme: () => void;
  colors: ThemeColors;
  font: string;
  updateColor: (key: keyof ThemeColors, value: string) => void;
  updateFont: (font: string) => void;
  resetTheme: () => void;
}

const ThemeContext = createContext<ThemeContextType | undefined>(undefined);

const THEME_STORAGE_KEY = 'voce_theme';
// The colours someone picked for themselves. The site's own colours are in index.css.
const COLORS_STORAGE_KEY = 'voche_custom_colors';
// Held the old green theme for every visitor, picked or not
const OLD_COLORS_STORAGE_KEY = 'voce_theme_colors';
const FONT_STORAGE_KEY = 'voce_theme_font';

/** The light mode colours of index.css, to show in the colour pickers. */
export const VOCHE_COLORS: ThemeColors = {
  primary: '210 100% 40%',
  secondary: '220 29% 93.9%',
  accent: '11.1 82.7% 61.6%',
};

const COLOR_KEYS = ['primary', 'secondary', 'accent'] as const;

function savedColors(): Partial<ThemeColors> {
  localStorage.removeItem(OLD_COLORS_STORAGE_KEY);
  try {
    return JSON.parse(localStorage.getItem(COLORS_STORAGE_KEY) || '{}') ?? {};
  } catch {
    return {};
  }
}

const DEFAULT_FONT = 'Inter'; // index.html loads it for everyone

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>(() => {
    const stored = localStorage.getItem(THEME_STORAGE_KEY);
    return (stored as Theme) || 'light';
  });

  const [customColors, setCustomColors] = useState<Partial<ThemeColors>>(savedColors);
  const colors: ThemeColors = { ...VOCHE_COLORS, ...customColors };

  const [font, setFont] = useState<string>(() => {
    return localStorage.getItem(FONT_STORAGE_KEY) || DEFAULT_FONT;
  });

  useEffect(() => {
    localStorage.setItem(THEME_STORAGE_KEY, theme);
    document.documentElement.classList.toggle('dark', theme === 'dark');
  }, [theme]);

  useEffect(() => {
    if (Object.keys(customColors).length > 0) {
      localStorage.setItem(COLORS_STORAGE_KEY, JSON.stringify(customColors));
    } else {
      localStorage.removeItem(COLORS_STORAGE_KEY);
    }

    // Only a picked colour is set here, so that index.css decides everything else in light and dark mode
    const root = document.documentElement;
    const set = (name: string, value?: string) =>
      value ? root.style.setProperty(name, value) : root.style.removeProperty(name);
    COLOR_KEYS.forEach((key) => {
      const color = customColors[key];
      set(`--${key}`, color);
      set(`--${key}-foreground`, color && textColorOn(color));
    });
    set('--primary-hover', customColors.primary);
    set('--ring', customColors.primary);
  }, [customColors]);

  useEffect(() => {
    localStorage.setItem(FONT_STORAGE_KEY, font);
    document.documentElement.style.setProperty('--font-sans', font);

    // Another font is only loaded for the people who picked it. All of them exist in these two weights
    if (font !== DEFAULT_FONT && !document.getElementById(`font-${font}`)) {
      const link = document.createElement('link');
      link.id = `font-${font}`;
      link.rel = 'stylesheet';
      link.href = `https://fonts.googleapis.com/css2?family=${encodeURIComponent(font)}:wght@400;700&display=swap`;
      document.head.appendChild(link);
    }

    // Inject dynamic style to override Tailwind's font-sans
    // This ensures it applies everywhere
    const styleId = 'dynamic-font-style';
    let styleTag = document.getElementById(styleId) as HTMLStyleElement;
    if (!styleTag) {
      styleTag = document.createElement('style');
      styleTag.id = styleId;
      document.head.appendChild(styleTag);
    }
    styleTag.innerHTML = `
      body, .font-sans { font-family: '${font}', sans-serif !important; }
    `;
  }, [font]);

  const toggleTheme = () => {
    setTheme(prev => (prev === 'light' ? 'dark' : 'light'));
  };

  const updateColor = (key: keyof ThemeColors, value: string) => {
    setCustomColors(prev => ({ ...prev, [key]: value }));
  };

  const updateFont = (newFont: string) => {
    setFont(newFont);
  };

  const resetTheme = () => {
    setCustomColors({});
    setFont(DEFAULT_FONT);
  };

  return (
    <ThemeContext.Provider value={{
      theme,
      toggleTheme,
      colors,
      font,
      updateColor,
      updateFont,
      resetTheme
    }}>
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme() {
  const context = useContext(ThemeContext);
  if (context === undefined) {
    throw new Error('useTheme must be used within a ThemeProvider');
  }
  return context;
}