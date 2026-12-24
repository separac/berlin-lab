/** Line icons for the HUD (24 px grid, stroke follows currentColor). No icon font, no extra download. */
import type { ReactNode, SVGProps } from "react";

function Icon({ children, ...rest }: SVGProps<SVGSVGElement> & { children: ReactNode }) {
  return (
    <svg
      viewBox="0 0 24 24"
      width="20"
      height="20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      {...rest}
    >
      {children}
    </svg>
  );
}

export const IconPlay = () => (
  <Icon>
    <path d="M8 5.5v13l10.5-6.5z" fill="currentColor" stroke="none" />
  </Icon>
);
export const IconPause = () => (
  <Icon>
    <rect x="7" y="5.5" width="3.4" height="13" rx="1" fill="currentColor" stroke="none" />
    <rect x="13.6" y="5.5" width="3.4" height="13" rx="1" fill="currentColor" stroke="none" />
  </Icon>
);
export const IconOrbit = () => (
  <Icon>
    <path d="M12 4l7 4v8l-7 4-7-4V8z" />
    <path d="M5 8l7 4 7-4M12 12v8" />
  </Icon>
);
export const IconTop = () => (
  <Icon>
    <rect x="4.5" y="4.5" width="15" height="15" rx="2" />
    <path d="M9 4.5v15M4.5 12h15" opacity="0.55" />
    <circle cx="14.5" cy="8.5" r="1.4" fill="currentColor" stroke="none" />
  </Icon>
);
export const IconStreet = () => (
  <Icon>
    <circle cx="12" cy="4.8" r="1.8" />
    <path d="M12 8v6m0 0l-3 6m3-6l3 6M8 11l4-2 4 2" />
  </Icon>
);
export const IconRound = () => (
  <Icon>
    <path d="M20 12a8 8 0 1 1-2.6-5.9" />
    <path d="M20 4.5v4h-4" />
    <circle cx="12" cy="12" r="1.6" fill="currentColor" stroke="none" />
  </Icon>
);
export const IconHome = () => (
  <Icon>
    <path d="M4 11l8-6.5 8 6.5" />
    <path d="M6.5 9.5V19h11V9.5" />
  </Icon>
);
export const IconPlus = () => (
  <Icon>
    <path d="M12 5v14M5 12h14" />
  </Icon>
);
export const IconMinus = () => (
  <Icon>
    <path d="M5 12h14" />
  </Icon>
);
export const IconLayers = () => (
  <Icon>
    <path d="M12 4l8.5 4.5L12 13 3.5 8.5z" />
    <path d="M3.5 12.5L12 17l8.5-4.5M3.5 16.3L12 20.8l8.5-4.5" opacity="0.7" />
  </Icon>
);
export const IconMap = () => (
  <Icon>
    <path d="M9 4.5l-5 2v13l5-2 6 2 5-2v-13l-5 2z" />
    <path d="M9 4.5v13M15 6.5v13" opacity="0.6" />
  </Icon>
);
export const IconClose = () => (
  <Icon>
    <path d="M6 6l12 12M18 6L6 18" />
  </Icon>
);
export const IconCalendar = () => (
  <Icon width="16" height="16">
    <rect x="4" y="5.5" width="16" height="14" rx="2" />
    <path d="M4 10h16M8.5 3.5v4M15.5 3.5v4" />
  </Icon>
);
export const IconKeyboard = () => (
  <Icon>
    <rect x="3" y="6.5" width="18" height="11" rx="2" />
    <path d="M7 10.5h.01M10.5 10.5h.01M14 10.5h.01M17.5 10.5h.01M8 14h8" />
  </Icon>
);
export const IconLink = () => (
  <Icon width="16" height="16">
    <path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1" />
    <path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1" />
  </Icon>
);
export const IconInfo = () => (
  <Icon width="16" height="16">
    <circle cx="12" cy="12" r="8.5" />
    <path d="M12 11v5M12 8h.01" />
  </Icon>
);
export const IconSunset = () => (
  <Icon>
    <path d="M3 18h18M7 21.5h10M6.5 14.5a5.5 5.5 0 0 1 11 0M12 3v4M9.8 5.2 12 7.4l2.2-2.2M4 9.5l1.6 1.2M20 9.5l-1.6 1.2" />
  </Icon>
);
