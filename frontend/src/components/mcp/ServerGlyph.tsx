import type { CSSProperties, ReactElement } from 'react';

export type ServerGlyphSize = 'sm' | 'md' | 'lg';

export interface ServerGlyphProps {
  name: string;
  category?: string;
  size?: ServerGlyphSize;
  className?: string;
}

interface GlyphPalette {
  from: string;
  to: string;
  glow: string;
}

const CATEGORY_PALETTES: Record<string, GlyphPalette> = {
  development: {
    from: '#38bdf8',
    to: '#6366f1',
    glow: 'rgba(56, 189, 248, 0.35)',
  },
  database: {
    from: '#34d399',
    to: '#0d9488',
    glow: 'rgba(52, 211, 153, 0.32)',
  },
  design: {
    from: '#f472b6',
    to: '#8b5cf6',
    glow: 'rgba(244, 114, 182, 0.32)',
  },
  productivity: {
    from: '#fbbf24',
    to: '#f97316',
    glow: 'rgba(251, 191, 36, 0.32)',
  },
  ai: {
    from: '#a78bfa',
    to: '#6366f1',
    glow: 'rgba(167, 139, 250, 0.35)',
  },
  cloud: {
    from: '#22d3ee',
    to: '#3b82f6',
    glow: 'rgba(34, 211, 238, 0.32)',
  },
  security: {
    from: '#fb7185',
    to: '#dc2626',
    glow: 'rgba(251, 113, 133, 0.32)',
  },
  analytics: {
    from: '#2dd4bf',
    to: '#2563eb',
    glow: 'rgba(45, 212, 191, 0.32)',
  },
};

const FALLBACK_PALETTES: ReadonlyArray<GlyphPalette> = [
  CATEGORY_PALETTES.development,
  CATEGORY_PALETTES.design,
  CATEGORY_PALETTES.database,
  CATEGORY_PALETTES.productivity,
  CATEGORY_PALETTES.ai,
  CATEGORY_PALETTES.cloud,
];

function hashString(value: string): number {
  let hash = 0;
  for (let index = 0; index < value.length; index += 1) {
    hash = (hash * 31 + value.charCodeAt(index)) >>> 0;
  }
  return hash;
}

function getPalette(category: string | undefined, name: string): GlyphPalette {
  const key = (category ?? '').trim().toLowerCase();
  if (key && CATEGORY_PALETTES[key]) {
    return CATEGORY_PALETTES[key];
  }
  const fallbackIndex = hashString(`${category ?? ''}:${name}`) % FALLBACK_PALETTES.length;
  return FALLBACK_PALETTES[fallbackIndex];
}

/**
 * Deterministic 1-2 character monogram derived from the server name.
 * Common generic tokens ("MCP", "Server") are skipped so branded glyphs stay recognizable.
 */
export function getServerMonogram(name: string): string {
  const tokens = name
    .split(/[^A-Za-z0-9]+/)
    .filter(Boolean)
    .filter((token) => !/^(mcp|server|official|the|api)$/i.test(token));

  const source = tokens.length > 0 ? tokens : name.split(/[^A-Za-z0-9]+/).filter(Boolean);
  if (source.length === 0) {
    return 'MC';
  }
  if (source.length === 1) {
    return source[0].slice(0, 2).toUpperCase();
  }
  return `${source[0][0] ?? ''}${source[1][0] ?? ''}`.toUpperCase();
}

export function ServerGlyph({
  name,
  category,
  size = 'md',
  className = '',
}: ServerGlyphProps): ReactElement {
  const palette = getPalette(category, name);
  const monogram = getServerMonogram(name);
  const angle = 120 + (hashString(name) % 80);

  const style = {
    '--glyph-from': palette.from,
    '--glyph-to': palette.to,
    '--glyph-glow': palette.glow,
    '--glyph-angle': `${angle}deg`,
  } as CSSProperties;

  return (
    <span
      className={[
        'server-glyph',
        `server-glyph-${size}`,
        className,
      ]
        .filter(Boolean)
        .join(' ')}
      style={style}
      aria-hidden="true"
    >
      <span className="server-glyph-letter">{monogram}</span>
    </span>
  );
}
