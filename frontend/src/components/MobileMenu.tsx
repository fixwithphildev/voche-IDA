import { useEffect, useState } from "react";
import { Link, NavLink } from "react-router-dom";
import * as Dialog from "@radix-ui/react-dialog";
import { Menu, Moon, Sun, X, type LucideIcon } from "lucide-react";
import { Button } from "./ui/button";
import { useTheme } from "../contexts/ThemeContext";

export interface NavItem {
  path: string;
  label: string;
  /** Clearer name for the phone menu, where there is room for it. */
  menuLabel?: string;
  icon: LucideIcon;
}

interface MobileMenuProps {
  items: NavItem[];
  isAuthenticated: boolean;
}

const rowClass =
  "flex w-full items-center gap-4 min-h-12 px-4 rounded-lg text-base font-medium transition-colors cursor-pointer";

/** The main menu on phones and tablets, where the header has no room for the links. */
export default function MobileMenu({ items, isAuthenticated }: MobileMenuProps) {
  const [open, setOpen] = useState(false);
  const { theme, toggleTheme } = useTheme();
  const close = () => setOpen(false);

  // Turning a tablet sideways can bring the full header back while the panel is open
  useEffect(() => {
    const wide = window.matchMedia("(min-width: 1024px)");
    const onChange = () => wide.matches && setOpen(false);
    wide.addEventListener("change", onChange);
    return () => wide.removeEventListener("change", onChange);
  }, []);

  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Trigger asChild>
        <Button
          variant="ghost"
          size="icon"
          aria-label="Open menu"
          className="lg:hidden shrink-0 w-11 h-11 rounded-full cursor-pointer [&_svg]:size-6"
        >
          <Menu size={24} aria-hidden="true" />
        </Button>
      </Dialog.Trigger>

      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/50 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=open]:fade-in-0 data-[state=closed]:fade-out-0" />
        <Dialog.Content
          aria-describedby={undefined}
          className="fixed inset-y-0 right-0 z-50 flex w-[85vw] max-w-xs flex-col overflow-y-auto border-l border-border bg-card text-card-foreground p-4 shadow-xl data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=open]:fade-in-0 data-[state=closed]:fade-out-0"
        >
          <div className="flex items-center justify-between pl-4 mb-2">
            <Dialog.Title className="text-lg font-bold">Menu</Dialog.Title>
            <Dialog.Close asChild>
              <Button variant="ghost" size="icon" aria-label="Close menu" className="w-11 h-11 rounded-full cursor-pointer [&_svg]:size-6">
                <X size={22} aria-hidden="true" />
              </Button>
            </Dialog.Close>
          </div>

          <nav aria-label="Main menu" className="flex flex-col gap-1">
            {items.map(({ path, label, menuLabel, icon: Icon }) => (
              <NavLink
                key={path}
                to={path}
                end={path === "/"}
                onClick={close}
                className={({ isActive }) =>
                  `${rowClass} ${isActive ? "bg-primary-color text-primary-foreground" : "text-foreground hover:bg-primary-color/10"}`
                }
              >
                <Icon size={20} aria-hidden="true" />
                {menuLabel ?? label}
              </NavLink>
            ))}
          </nav>

          {/* From tablet size up, this button is in the header */}
          <div className="md:hidden mt-3 pt-3 border-t border-border">
            <button type="button" onClick={toggleTheme} className={`${rowClass} text-foreground hover:bg-primary-color/10`}>
              {theme === "dark" ? <Sun size={20} aria-hidden="true" /> : <Moon size={20} aria-hidden="true" />}
              {theme === "dark" ? "Light mode" : "Dark mode"}
            </button>
          </div>

          {!isAuthenticated && (
            <div className="mt-auto pt-6 flex flex-col gap-3">
              <Button asChild className="w-full">
                <Link to="/signup" onClick={close}>Join VOCHE</Link>
              </Button>
              <Button asChild variant="outline" className="w-full">
                <Link to="/sign-in" onClick={close}>Sign in</Link>
              </Button>
            </div>
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
