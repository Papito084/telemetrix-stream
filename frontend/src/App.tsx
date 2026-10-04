import { useState } from 'react';
import { Sidebar, type NavPage } from './components/layout/Sidebar';
import { DashboardPage } from './pages/DashboardPage';
import { FleetPage } from './pages/FleetPage';
import { AnomaliesPage } from './pages/AnomaliesPage';
import { AnalyticsPage } from './pages/AnalyticsPage';
import { ErrorBoundary } from './components/common/ErrorBoundary';

/**
 * Root application shell — sidebar navigation + page content area.
 * Uses local state instead of react-router; no external routing dependency needed.
 */
export default function App() {
  const [page, setPage] = useState<NavPage>('dashboard');

  return (
    <ErrorBoundary fallbackTitle="Application Error">
      <div className="flex h-screen w-screen overflow-hidden bg-telemetrix-bg text-slate-100">
        <Sidebar activePage={page} onNavigate={setPage} />

        <main className="flex flex-col flex-1 min-w-0 min-h-0 overflow-hidden">
          <ErrorBoundary fallbackTitle="Page Error">
            {page === 'dashboard' && <DashboardPage />}
            {page === 'fleet' && <FleetPage />}
            {page === 'anomalies' && <AnomaliesPage />}
            {page === 'analytics' && <AnalyticsPage />}
          </ErrorBoundary>
        </main>
      </div>
    </ErrorBoundary>
  );
}

