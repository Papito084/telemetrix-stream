import { LayoutDashboard, Truck, AlertTriangle, BarChart3 } from 'lucide-react';
import clsx from 'clsx';

export type NavPage = 'dashboard' | 'fleet' | 'anomalies' | 'analytics';

interface SidebarProps {
  activePage: NavPage;
  onNavigate: (page: NavPage) => void;
}

interface NavItem {
  page: NavPage;
  icon: React.ReactNode;
  label: string;
}

const NAV_ITEMS: NavItem[] = [
  { page: 'dashboard', icon: <LayoutDashboard size={20} />, label: 'Dashboard' },
  { page: 'fleet',     icon: <Truck size={20} />,           label: 'Fleet' },
  { page: 'anomalies', icon: <AlertTriangle size={20} />,   label: 'Anomalies' },
  { page: 'analytics', icon: <BarChart3 size={20} />,       label: 'Analytics' },
];

/**
 * Icon-based left sidebar navigation.
 */
export function Sidebar({ activePage, onNavigate }: SidebarProps) {
  return (
    <aside className="flex flex-col w-16 bg-telemetrix-surface border-r border-telemetrix-border flex-shrink-0 py-4 gap-1">
      {NAV_ITEMS.map(({ page, icon, label }) => (
        <button
          key={page}
          onClick={() => onNavigate(page)}
          title={label}
          aria-label={label}
          className={clsx(
            'relative flex flex-col items-center justify-center w-full py-3 gap-1 group',
            'text-xs font-mono transition-colors duration-150',
            activePage === page
              ? 'text-telemetrix-amber'
              : 'text-telemetrix-muted hover:text-slate-300'
          )}
        >
          {/* Active indicator bar */}
          {activePage === page && (
            <span className="absolute left-0 top-1/2 -translate-y-1/2 w-0.5 h-8 bg-telemetrix-amber rounded-r" />
          )}

          <span
            className={clsx(
              'flex items-center justify-center w-9 h-9 rounded-lg transition-colors',
              activePage === page
                ? 'bg-telemetrix-amber/10'
                : 'group-hover:bg-slate-700/50'
            )}
          >
            {icon}
          </span>

          <span className="text-[9px] uppercase tracking-wider leading-none">
            {label}
          </span>
        </button>
      ))}
    </aside>
  );
}
