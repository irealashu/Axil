import React from 'react';

interface LesilLogoProps extends React.SVGProps<SVGSVGElement> {
  className?: string;
}

export function LesilLogo({ className = 'w-7 h-7', ...props }: LesilLogoProps) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 512 512"
      className={className}
      aria-label="Lesil Logo"
      role="img"
      {...props}
    >
      <defs>
        <radialGradient id="nav-lesil-glow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#10b981" stopOpacity="0.32" />
          <stop offset="60%" stopColor="#0891b2" stopOpacity="0.08" />
          <stop offset="100%" stopColor="#000000" stopOpacity="0" />
        </radialGradient>

        <linearGradient id="nav-lesil-top" x1="20%" y1="0%" x2="80%" y2="100%">
          <stop offset="0%" stopColor="#6ee7b7" />
          <stop offset="35%" stopColor="#34d399" />
          <stop offset="70%" stopColor="#059669" />
          <stop offset="100%" stopColor="#047857" />
        </linearGradient>

        <linearGradient id="nav-lesil-left" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#14b8a6" />
          <stop offset="25%" stopColor="#0d9488" />
          <stop offset="65%" stopColor="#0f766e" />
          <stop offset="100%" stopColor="#042f2e" />
        </linearGradient>

        <linearGradient id="nav-lesil-right" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#0284c7" />
          <stop offset="35%" stopColor="#0369a1" />
          <stop offset="75%" stopColor="#075985" />
          <stop offset="100%" stopColor="#082f49" />
        </linearGradient>

        <linearGradient id="nav-lesil-front-left" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#34d399" />
          <stop offset="50%" stopColor="#059669" />
          <stop offset="100%" stopColor="#065f46" />
        </linearGradient>

        <linearGradient id="nav-lesil-front-right" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#38bdf8" />
          <stop offset="50%" stopColor="#0284c7" />
          <stop offset="100%" stopColor="#075985" />
        </linearGradient>

        <linearGradient id="nav-lesil-plasma" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#ffffff" />
          <stop offset="20%" stopColor="#a7f3d0" />
          <stop offset="55%" stopColor="#34d399" />
          <stop offset="85%" stopColor="#06b6d4" />
          <stop offset="100%" stopColor="#38bdf8" />
        </linearGradient>

        <linearGradient id="nav-lesil-spec-top" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0.95" />
          <stop offset="40%" stopColor="#a7f3d0" stopOpacity="0.8" />
          <stop offset="100%" stopColor="#34d399" stopOpacity="0.3" />
        </linearGradient>

        <linearGradient id="nav-lesil-spec-spine" x1="0%" y1="0%" x2="0%" y2="100%">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0.9" />
          <stop offset="30%" stopColor="#6ee7b7" stopOpacity="0.8" />
          <stop offset="70%" stopColor="#0d9488" stopOpacity="0.6" />
          <stop offset="100%" stopColor="#042f2e" stopOpacity="0.2" />
        </linearGradient>

        <linearGradient id="nav-lesil-void" x1="0%" y1="0%" x2="0%" y2="100%">
          <stop offset="0%" stopColor="#020617" />
          <stop offset="60%" stopColor="#041b1a" />
          <stop offset="100%" stopColor="#062e2b" />
        </linearGradient>

        <filter id="nav-lesil-shadow" x="-40%" y="-40%" width="180%" height="180%">
          <feDropShadow dx="0" dy="24" stdDeviation="20" floodColor="#020617" floodOpacity="0.9" />
        </filter>

        <filter id="nav-lesil-laser" x="-30%" y="-30%" width="160%" height="160%">
          <feGaussianBlur stdDeviation="6" result="blur1" />
          <feGaussianBlur stdDeviation="2" result="blur2" />
          <feMerge>
            <feMergeNode in="blur1" />
            <feMergeNode in="blur2" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>

      <circle cx="256" cy="256" r="235" fill="url(#nav-lesil-glow)" />
      <ellipse cx="256" cy="460" rx="170" ry="38" fill="#010409" opacity="0.75" />

      <g filter="url(#nav-lesil-shadow)">
        <path d="M 256 52 L 78 155 L 78 355 L 256 458 L 256 255 Z" fill="url(#nav-lesil-left)" />
        <path d="M 256 52 L 434 155 L 434 355 L 256 458 L 256 255 Z" fill="url(#nav-lesil-right)" />
        <path d="M 256 52 L 434 155 L 256 255 L 78 155 Z" fill="url(#nav-lesil-top)" />

        <g>
          <path d="M 256 120 L 372 186 L 372 340 L 256 406 L 140 340 L 140 186 Z" fill="url(#nav-lesil-void)" />
          <path d="M 140 186 L 256 252 L 256 406 L 140 340 Z" fill="#042b26" opacity="0.92" />
          <path d="M 256 252 L 372 186 L 372 340 L 256 406 Z" fill="#032136" opacity="0.95" />
          <path d="M 256 120 L 372 186 L 256 252 L 140 186 Z" fill="#064e44" opacity="0.8" />
        </g>

        <path d="M 180 144 L 228 144 L 228 318 L 180 354 Z" fill="url(#nav-lesil-front-left)" />
        <path d="M 180 354 L 228 318 L 352 318 L 336 354 Z" fill="url(#nav-lesil-front-right)" />

        <path d="M 78 155 L 256 52" stroke="url(#nav-lesil-spec-top)" strokeWidth="4.5" strokeLinecap="round" fill="none" />
        <path d="M 256 52 L 434 155" stroke="url(#nav-lesil-spec-top)" strokeWidth="3" strokeLinecap="round" fill="none" opacity="0.8" />
        <path d="M 256 255 L 256 458" stroke="url(#nav-lesil-spec-spine)" strokeWidth="3.5" strokeLinecap="round" fill="none" />
        <path d="M 78 155 L 78 355" stroke="#34d399" strokeWidth="2.5" strokeLinecap="round" fill="none" opacity="0.6" />
        <path d="M 434 155 L 434 355" stroke="#38bdf8" strokeWidth="2" strokeLinecap="round" fill="none" opacity="0.5" />
        <path d="M 78 355 L 256 458 L 434 355" stroke="#10b981" strokeWidth="2" strokeLinecap="round" fill="none" opacity="0.4" />

        <g filter="url(#nav-lesil-laser)">
          <path d="M 204 164 L 204 334 L 334 334" fill="none" stroke="url(#nav-lesil-plasma)" strokeWidth="16" strokeLinecap="round" strokeLinejoin="round" />
          <polygon points="354,334 330,322 336,334 330,346" fill="#ffffff" />
          <circle cx="204" cy="164" r="8" fill="#ffffff" />
          <circle cx="204" cy="334" r="7" fill="#6ee7b7" />
          <circle cx="334" cy="334" r="6" fill="#38bdf8" />
        </g>

        <g transform="translate(256, 52)">
          <ellipse cx="0" cy="0" rx="14" ry="1.5" fill="#ffffff" opacity="0.9" />
          <ellipse cx="0" cy="0" rx="1.5" ry="14" fill="#ffffff" opacity="0.9" />
          <circle cx="0" cy="0" r="3" fill="#ffffff" />
        </g>
      </g>
    </svg>
  );
}
