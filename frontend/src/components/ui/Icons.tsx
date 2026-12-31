import type { ReactNode, SVGProps } from 'react';

export type IconProps = SVGProps<SVGSVGElement> & { size?: number };

interface IconBaseProps extends IconProps {
  children: ReactNode;
}

function IconBase({ size = 16, children, ...props }: IconBaseProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.5}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
      {...props}
    >
      {children}
    </svg>
  );
}

export function DashboardIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <rect x="3" y="3" width="6" height="6" rx="1.5" />
      <rect x="11" y="3" width="6" height="6" rx="1.5" />
      <rect x="3" y="11" width="6" height="6" rx="1.5" />
      <rect x="11" y="11" width="6" height="6" rx="1.5" />
    </IconBase>
  );
}

export function WorkspaceIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <path d="M3 5.5A1.5 1.5 0 0 1 4.5 4h3.9l1.5 1.8h5.6A1.5 1.5 0 0 1 17 7.3v7.2a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 3 14.5v-9Z" />
    </IconBase>
  );
}

export function DiscoverIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <circle cx="10" cy="10" r="7" />
      <path d="m12.8 7.2-1.8 4.4-4.4 1.8 1.8-4.4 4.4-1.8Z" />
    </IconBase>
  );
}

export function IntegrationsIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <path d="M8 6.5V3.5M12 6.5V3.5M6.5 6.5h7v3.2a3.5 3.5 0 0 1-7 0V6.5ZM10 13.2v3.3" />
    </IconBase>
  );
}

export function SettingsIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <circle cx="10" cy="10" r="2.75" />
      <path d="M10 3v1.5M10 15.5V17M3 10h1.5M15.5 10H17M5.05 5.05l1.06 1.06M13.89 13.89l1.06 1.06M14.95 5.05l-1.06 1.06M6.11 13.89l-1.06 1.06" />
    </IconBase>
  );
}

export function MenuIcon({ size = 18, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <path d="M3.5 5.5h13M3.5 10h13M3.5 14.5h13" />
    </IconBase>
  );
}

export function CloseIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <path d="M5 5l10 10M15 5L5 15" />
    </IconBase>
  );
}

export function PlusIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <path d="M10 4.5v11M4.5 10h11" />
    </IconBase>
  );
}

export function SearchIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <circle cx="9" cy="9" r="5.5" />
      <path d="m13.2 13.2 3.3 3.3" />
    </IconBase>
  );
}

export function SparklesIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <path d="M10 3.5 11.4 7.6 15.5 9l-4.1 1.4L10 14.5l-1.4-4.1L4.5 9l4.1-1.4L10 3.5ZM15.2 13.2l.6 1.6 1.6.6-1.6.6-.6 1.6-.6-1.6-1.6-.6 1.6-.6.6-1.6Z" />
    </IconBase>
  );
}

export function ServerIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <rect x="3" y="3.5" width="14" height="5" rx="1.2" />
      <rect x="3" y="11.5" width="14" height="5" rx="1.2" />
      <circle cx="6.2" cy="6" r="0.7" fill="currentColor" />
      <circle cx="6.2" cy="14" r="0.7" fill="currentColor" />
    </IconBase>
  );
}

export function CheckIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <path d="m4.5 10.5 3.5 3.5 7.5-8" />
    </IconBase>
  );
}

export function InfoIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <circle cx="10" cy="10" r="7" />
      <path d="M10 9.2v4.3M10 6.5h.01" />
    </IconBase>
  );
}

export function TrashIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <path d="M4.5 5.5h11M7.8 5.5V4h4.4v1.5M6.2 5.5l.6 10.2a1 1 0 0 0 1 .8h4.4a1 1 0 0 0 1-.8l.6-10.2" />
    </IconBase>
  );
}

export function ArrowRightIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <path d="M4.5 10h11M11.5 5.5 16 10l-4.5 4.5" />
    </IconBase>
  );
}

/* --------------------------------------------------------------------------
   Extended icon set
   -------------------------------------------------------------------------- */

export function ActivityIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <path d="M2.5 10h3.1l1.9-4.8 3.4 9.6 2-4.8h4.6" />
    </IconBase>
  );
}

export function AlertTriangleIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <path d="M8.9 3.9 2.7 14.5a1.2 1.2 0 0 0 1 1.8h12.6a1.2 1.2 0 0 0 1-1.8L11.1 3.9a1.3 1.3 0 0 0-2.2 0Z" />
      <path d="M10 7.6v3.3M10 13.7h.01" />
    </IconBase>
  );
}

export function BoltIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <path d="M11.2 2.8 4.8 11h4.1l-.7 6.2 6.9-8.2h-4.2l.3-6.2Z" />
    </IconBase>
  );
}

export function BoxIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <path d="M10 2.6 16.9 6.5v7L10 17.4 3.1 13.5v-7L10 2.6Z" />
      <path d="M3.1 6.5 10 10.4l6.9-3.9M10 10.4v7" />
    </IconBase>
  );
}

export function ChevronRightIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <path d="m7.5 5 5 5-5 5" />
    </IconBase>
  );
}

export function ClockIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <circle cx="10" cy="10" r="7.2" />
      <path d="M10 5.8V10l2.8 1.7" />
    </IconBase>
  );
}

export function CpuIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <rect x="6.2" y="6.2" width="7.6" height="7.6" rx="1.6" />
      <rect x="8.7" y="8.7" width="2.6" height="2.6" rx="0.7" />
      <path d="M8.6 3.2v3M11.4 3.2v3M8.6 13.8v3M11.4 13.8v3M3.2 8.6h3M3.2 11.4h3M13.8 8.6h3M13.8 11.4h3" />
    </IconBase>
  );
}

export function ExternalLinkIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <path d="M11.2 3.5h5.3v5.3M16.2 3.8 9.1 10.9" />
      <path d="M8.4 5H5.5A1.5 1.5 0 0 0 4 6.5v8A1.5 1.5 0 0 0 5.5 16h8a1.5 1.5 0 0 0 1.5-1.5v-2.9" />
    </IconBase>
  );
}

export function FlowIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <rect x="2.5" y="8" width="4" height="4" rx="1.2" />
      <rect x="13.5" y="2.5" width="4" height="4" rx="1.2" />
      <rect x="13.5" y="13.5" width="4" height="4" rx="1.2" />
      <path d="M6.5 10h2a2 2 0 0 0 2-2V5h3M8.5 10a2 2 0 0 1 2 2v1.5h3" />
    </IconBase>
  );
}

export function KeyIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <circle cx="6.4" cy="13.6" r="3.1" />
      <path d="m8.7 11.3 7.4-7.4M13.7 6.3l2.2 2.2M11.4 8.6l2 2" />
    </IconBase>
  );
}

export function LayersIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <path d="m10 2.8 7.2 3.8L10 10.4 2.8 6.6 10 2.8Z" />
      <path d="m3.2 10 6.8 3.6 6.8-3.6M3.2 13.4 10 17l6.8-3.6" />
    </IconBase>
  );
}

export function LinkIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <path d="M8.3 11.7a3.3 3.3 0 0 0 4.7 0l2.3-2.3a3.3 3.3 0 0 0-4.7-4.7L9.4 5.9" />
      <path d="M11.7 8.3a3.3 3.3 0 0 0-4.7 0l-2.3 2.3a3.3 3.3 0 0 0 4.7 4.7l1.2-1.2" />
    </IconBase>
  );
}

export function LockIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <rect x="4.2" y="8.8" width="11.6" height="8.2" rx="2" />
      <path d="M6.8 8.8V6.6a3.2 3.2 0 0 1 6.4 0v2.2M10 12.2v2" />
    </IconBase>
  );
}

export function PlayIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <path d="M6.4 3.8 16 10l-9.6 6.2V3.8Z" />
    </IconBase>
  );
}

export function RefreshIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <path d="M16.4 8.6A6.7 6.7 0 0 0 4.4 6.2L2.8 8M3.6 11.4a6.7 6.7 0 0 0 12 2.4l1.6-1.8" />
      <path d="M2.8 4.3V8h3.7M17.2 15.7V12h-3.7" />
    </IconBase>
  );
}

export function ShieldIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <path d="M10 2.6 16.4 5v4.7c0 3.6-2.5 6.4-6.4 7.7-3.9-1.3-6.4-4.1-6.4-7.7V5L10 2.6Z" />
    </IconBase>
  );
}

export function TerminalIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <rect x="2.5" y="3.5" width="15" height="13" rx="2.2" />
      <path d="m6 8 2.4 2.2L6 12.4M10.5 12.6h3.5" />
    </IconBase>
  );
}

export function WrenchIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <g transform="translate(0.5 0.5) scale(0.9)">
        <path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z" />
      </g>
    </IconBase>
  );
}

export function ZapIcon({ size = 16, ...props }: IconProps) {
  return (
    <IconBase size={size} {...props}>
      <path d="M11 2.8 5.2 10h3.9l-.5 7.2 5.9-8.2h-3.9L11 2.8Z" />
      <path d="M2.8 7.5h2M2.2 11h2.2" />
    </IconBase>
  );
}
