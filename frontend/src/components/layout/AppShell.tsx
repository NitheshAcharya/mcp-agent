import { useCallback, useEffect, useState, type ReactNode } from 'react';
import { useAppState } from '../../hooks';
import { DemoBanner } from './DemoBanner';
import { Sidebar } from './Sidebar';
import { TopBar } from './TopBar';

export function AppShell({ children }: { children: ReactNode }) {
  const { activeRoute } = useAppState();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const closeMobileNav = useCallback(() => {
    setMobileNavOpen(false);
  }, []);

  const toggleMobileNav = useCallback(() => {
    setMobileNavOpen((prev) => !prev);
  }, []);

  useEffect(() => {
    setMobileNavOpen(false);
  }, [activeRoute]);

  useEffect(() => {
    if (!mobileNavOpen) return;

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setMobileNavOpen(false);
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => {
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [mobileNavOpen]);

  return (
    <div className="app-shell">
      <Sidebar open={mobileNavOpen} onClose={closeMobileNav} />
      <div
        className={['sidebar-backdrop', mobileNavOpen ? 'is-open' : '']
          .filter(Boolean)
          .join(' ')}
        aria-hidden="true"
        onClick={closeMobileNav}
      />
      <div className="app-workspace-column">
        <TopBar
          mobileNavOpen={mobileNavOpen}
          onToggleMobileNav={toggleMobileNav}
        />
        <DemoBanner />
        <main className="app-main">{children}</main>
      </div>
    </div>
  );
}
