'use client'

import React from 'react';
import { useMessages } from '@/lib/i18n';
import { messages } from './logo.messages';

interface LogoProps {
  className?: string;
  width?: number;
  height?: number;
  showText?: boolean;
  /** `plate` is for sitting on the orange nav plate: dark text, no orange base. */
  tone?: 'default' | 'plate';
  /** Hide the tagline on narrow screens. */
  compact?: boolean;
}

/**
 * CADVisor mark: a two-stud tan brick seated on an orange plate, with a
 * terracotta one-stud brick stacked off-centre on top.
 */
export function Logo({ className = '', width = 40, height = 40, showText = true, tone = 'default', compact = false }: LogoProps) {
  const m = useMessages(messages);
  const onPlate = tone === 'plate';
  const seam = onPlate ? 'hsl(20 55% 12%)' : 'hsl(var(--brown))';
  const base = onPlate ? 'hsl(20 55% 12%)' : 'hsl(var(--plate))';

  return (
    <div className={`flex items-center gap-2.5 ${className}`}>
      <svg
        width={width}
        height={height}
        viewBox="0 0 40 40"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="flex-shrink-0"
        aria-hidden="true"
      >
        {/* top brick: terracotta, one stud */}
        <rect x="19.5" y="5" width="8" height="3.5" rx="1" fill="hsl(var(--primary))" stroke={seam} strokeWidth="1.2" />
        <rect x="14.5" y="8" width="18" height="10" rx="1.2" fill="hsl(var(--primary))" stroke={seam} strokeWidth="1.2" />
        {/* middle brick: tan, two studs (one hidden under the top brick) */}
        <rect x="6.5" y="15" width="8" height="3.5" rx="1" fill="hsl(41 55% 80%)" stroke={seam} strokeWidth="1.2" />
        <rect x="3.5" y="18" width="33" height="11" rx="1.2" fill="hsl(41 55% 80%)" stroke={seam} strokeWidth="1.2" />
        <path d="M5 19.6h30" stroke="#fff" strokeOpacity="0.55" strokeWidth="1" />
        {/* base plate */}
        <rect x="1.5" y="29" width="37" height="6" rx="1.2" fill={base} stroke={seam} strokeWidth="1.2" />
      </svg>

      {showText && (
        <div className="flex flex-col leading-tight">
          <span
            className={`font-display text-xl font-extrabold tracking-tight ${
              onPlate ? 'text-plate-foreground' : 'text-foreground'
            }`}
          >
            CAD<span className={onPlate ? '' : 'text-primary-deep dark:text-primary'}>Visor</span>
          </span>
          <span
            className={`-mt-0.5 whitespace-nowrap text-[10px] font-semibold uppercase tracking-[0.14em] ${compact ? 'hidden sm:block' : ''} ${
              onPlate ? 'text-plate-foreground/75' : 'text-muted-foreground'
            }`}
          >
            {m.tagline}
          </span>
        </div>
      )}
    </div>
  );
}

export function LogoIcon({ className = '', width = 40, height = 40 }: Omit<LogoProps, 'showText'>) {
  return <Logo className={className} width={width} height={height} showText={false} />;
}
