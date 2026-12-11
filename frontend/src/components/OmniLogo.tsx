import { useId } from 'react';

/**
 * OmniLocal AI — logo brand: nodo centrale (il modello) circondato da tre
 * satelliti (GPU locale, telefono, mesh) su gradiente brand.
 * Sostituisce il generico sparkle Gemini nella shell dell'app.
 */
export function OmniLogo({ size = 24, className = '' }: { size?: number; className?: string }) {
  const gid = useId().replace(/[:]/g, '');
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      className={className}
      role="img"
      aria-label="OmniLocal AI"
    >
      <defs>
        <linearGradient id={gid} x1="2" y1="2" x2="30" y2="30" gradientUnits="userSpaceOnUse">
          <stop stopColor="#2563EB" />
          <stop offset="0.52" stopColor="#059669" />
          <stop offset="1" stopColor="#D97706" />
        </linearGradient>
      </defs>
      <rect x="1" y="1" width="30" height="30" rx="9" fill={`url(#${gid})`} />
      <circle cx="16" cy="16" r="5.1" stroke="#fff" strokeWidth="2.3" fill="none" />
      <circle cx="16" cy="6.9" r="2" fill="#fff" />
      <circle cx="7.7" cy="21.6" r="2" fill="#fff" opacity="0.92" />
      <circle cx="24.3" cy="21.6" r="2" fill="#fff" opacity="0.92" />
      <path
        d="M16 9.3v2.1M13.8 19.3l-4.1 2M18.2 19.3l4.1 2"
        stroke="#fff"
        strokeWidth="1.4"
        strokeLinecap="round"
      />
    </svg>
  );
}