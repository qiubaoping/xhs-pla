import type { ReactNode } from 'react';

const stroke = {
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 1.7,
  strokeLinecap: 'round' as const,
  strokeLinejoin: 'round' as const,
};

export function IconSparkle({ className = 'h-4 w-4' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <path
        {...stroke}
        d="M12 3l1.6 4.6L18 9.2l-4.4 1.6L12 15.4l-1.6-4.6L6 9.2l4.4-1.6L12 3z"
      />
      <path {...stroke} d="M18.5 15.5l.7 2 2 .7-2 .7-.7 2-.7-2-2-.7 2-.7.7-2z" />
    </svg>
  );
}

export function IconRefresh({ className = 'h-4 w-4' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <path {...stroke} d="M20 12a8 8 0 11-2.3-5.6" />
      <path {...stroke} d="M20 4v4h-4" />
    </svg>
  );
}

export function IconCopy({ className = 'h-4 w-4' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <rect {...stroke} x="9" y="9" width="11" height="11" rx="2" />
      <path {...stroke} d="M5 15H4a1 1 0 01-1-1V4a1 1 0 011-1h10a1 1 0 011 1v1" />
    </svg>
  );
}

export function IconDownload({ className = 'h-4 w-4' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <path {...stroke} d="M12 4v11" />
      <path {...stroke} d="M8 11l4 4 4-4" />
      <path {...stroke} d="M5 19h14" />
    </svg>
  );
}

export function IconPlus({ className = 'h-4 w-4' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <path {...stroke} d="M12 5v14M5 12h14" />
    </svg>
  );
}

export function IconTrash({ className = 'h-4 w-4' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <path {...stroke} d="M4 7h16M10 7V5h4v2M6 7l1 12h10l1-12" />
    </svg>
  );
}

export function IconArrowUp({ className = 'h-4 w-4' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <path {...stroke} d="M12 19V5M6 11l6-6 6 6" />
    </svg>
  );
}

export function IconArrowDown({ className = 'h-4 w-4' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <path {...stroke} d="M12 5v14M6 13l6 6 6-6" />
    </svg>
  );
}

export function IconPlay({ className = 'h-4 w-4' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <path {...stroke} d="M8 5.5v13l10-6.5-10-6.5z" />
    </svg>
  );
}

export function IconCheck({ className = 'h-4 w-4' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <path {...stroke} d="M5 13l4 4 10-10" />
    </svg>
  );
}

export function IconAlert({ className = 'h-4 w-4' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <path {...stroke} d="M12 4l9 16H3l9-16z" />
      <path {...stroke} d="M12 10v4M12 17.5v.5" />
    </svg>
  );
}

export function IconVideo({ className = 'h-4 w-4' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <rect {...stroke} x="3" y="6" width="12" height="12" rx="2" />
      <path {...stroke} d="M15 10.5l6-3v9l-6-3" />
    </svg>
  );
}

export function IconPackage({ className = 'h-4 w-4' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <path {...stroke} d="M12 3l8 4v10l-8 4-8-4V7l8-4z" />
      <path {...stroke} d="M4 7l8 4 8-4M12 11v10" />
    </svg>
  );
}

export function IconScript({ className = 'h-4 w-4' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <path {...stroke} d="M6 3h9l4 4v14H6z" />
      <path {...stroke} d="M9 11h7M9 15h7M9 7h3" />
    </svg>
  );
}

export function IconFlame({ className = 'h-4 w-4' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <path {...stroke} d="M12 3c3 4 5 6 5 9a5 5 0 11-10 0c0-2 1-3 2-4 0 2 1 3 2 3 1 0 2-3 1-8z" />
    </svg>
  );
}

export function IconTarget({ className = 'h-4 w-4' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <circle {...stroke} cx="12" cy="12" r="8" />
      <circle {...stroke} cx="12" cy="12" r="3.5" />
    </svg>
  );
}

export function IconLink({ className = 'h-4 w-4' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <path {...stroke} d="M10 13a4 4 0 006 .5l2-2a4 4 0 00-5.7-5.6l-1 1" />
      <path {...stroke} d="M14 11a4 4 0 00-6-.5l-2 2A4 4 0 0011.7 18l1-1" />
    </svg>
  );
}

export function Icon({ name, className }: { name: ReactNode; className?: string }) {
  return <span className={className}>{name}</span>;
}
