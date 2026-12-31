import type { ReactNode } from "react";
import { ShieldCheck } from 'lucide-react';
import { cn } from '../../lib/utils';
import { BrandArcs } from './BrandArcs';

interface PageHeaderProps {
    title: string;
    description: string;
    badgeText?: string;
    action?: ReactNode;
    className?: string;
}

/** The same dark panel in light and dark mode, so the blue on a page is left to the buttons and links. */
export function PageHeader({ title, description, badgeText, action, className }: PageHeaderProps) {
    return (
        <div className={cn("relative overflow-hidden rounded-2xl border border-white/10 bg-brand-ink text-white shadow-md mb-8", className)}>
            <BrandArcs className="-right-20 -top-20 h-44 w-44 opacity-30 md:-right-14 md:-top-24 md:h-72 md:w-72" />

            <div className="relative z-10 p-6 md:p-10 flex flex-col md:flex-row md:items-center md:justify-between gap-6">
                <div className="space-y-3 max-w-3xl">
                    {badgeText && (
                        <div className="inline-flex items-center gap-2 bg-white/10 px-3 py-1 rounded-full text-xs font-semibold mb-2">
                            <ShieldCheck size={14} aria-hidden="true" />
                            {badgeText}
                        </div>
                    )}
                    <h1 className="text-3xl md:text-4xl font-semibold tracking-tight break-words text-white">{title}</h1>
                    <p className="text-white/90 text-lg leading-relaxed">
                        {description}
                    </p>
                </div>

                {action && (
                    <div className="flex-shrink-0">
                        {action}
                    </div>
                )}
            </div>
        </div>
    );
}
