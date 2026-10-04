import { useEffect, useState } from 'react';
import { Zap, Radio } from 'lucide-react';
import clsx from 'clsx';

interface HeaderProps {
  isConnected: boolean;
}

function utcTimeString(): string {
  return new Date().toUTCString().replace('GMT', 'UTC');
}

/**
 * Top navigation bar — Telemetrix branding, live WS status indicator,
 * and a real-time UTC clock updating every second.
 */
export function Header({ isConnected }: HeaderProps) {
  const [now, setNow] = useState(utcTimeString);

  useEffect(() => {
    const id = setInterval(() => setNow(utcTimeString()), 1_000);
    return () => clearInterval(id);
  }, []);

  return (
    <header className="flex items-center justify-between px-6 py-3 bg-telemetrix-surface border-b border-telemetrix-border flex-shrink-0">
      {/* Logo */}
      <div className="flex items-center gap-3">
        <div className="flex items-center justify-center w-8 h-8 bg-telemetrix-amber rounded-md">
          <Zap size={18} className="text-slate-900" strokeWidth={2.5} />
        </div>
        <div>
          <span className="text-lg font-bold tracking-widest text-slate-100 uppercase">
            Telemetrix
          </span>
          <span className="ml-2 text-xs text-telemetrix-muted tracking-wider uppercase">
            Stream Platform
          </span>
        </div>
      </div>

      {/* Right side */}
      <div className="flex items-center gap-6">
        {/* WebSocket status */}
        <div className="flex items-center gap-2">
          <Radio size={14} className={isConnected ? 'text-telemetrix-emerald' : 'text-telemetrix-muted'} />
          <div className="flex items-center gap-1.5">
            <span
              className={clsx(
                'w-2 h-2 rounded-full',
                isConnected
                  ? 'bg-telemetrix-emerald animate-pulse-dot'
                  : 'bg-telemetrix-muted'
              )}
            />
            <span
              className={clsx(
                'text-xs font-mono font-semibold tracking-widest uppercase',
                isConnected ? 'text-telemetrix-emerald' : 'text-telemetrix-muted'
              )}
            >
              {isConnected ? 'LIVE' : 'OFFLINE'}
            </span>
          </div>
        </div>

        {/* UTC clock */}
        <div className="text-xs font-mono text-telemetrix-muted tabular-nums">
          {now}
        </div>
      </div>
    </header>
  );
}
