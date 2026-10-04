import { useMemo } from 'react';

interface ThroughputGaugeProps {
  eventsPerSecond: number;
  /** Max gauge value (default 5000) */
  maxValue?: number;
}

const MIN_ANGLE = -135; // degrees, left bottom
const MAX_ANGLE = 135;  // degrees, right bottom
const cx = 120;
const cy = 120;
const R = 90;

function polarToCartesian(
  angleDeg: number,
  r: number
): { x: number; y: number } {
  const rad = ((angleDeg - 90) * Math.PI) / 180;
  return { x: cx + r * Math.cos(rad), y: cy + r * Math.sin(rad) };
}

function arcPath(startDeg: number, endDeg: number, r: number): string {
  const start = polarToCartesian(startDeg, r);
  const end = polarToCartesian(endDeg, r);
  const largeArc = endDeg - startDeg > 180 ? 1 : 0;
  return `M ${start.x} ${start.y} A ${r} ${r} 0 ${largeArc} 1 ${end.x} ${end.y}`;
}

/** Maps a value in [0, maxValue] to a degree in [MIN_ANGLE, MAX_ANGLE] */
function valueToDeg(value: number, maxValue: number): number {
  const pct = Math.min(1, Math.max(0, value / maxValue));
  return MIN_ANGLE + pct * (MAX_ANGLE - MIN_ANGLE);
}

/**
 * SVG speedometer gauge for events/second.
 * Color zones: emerald 0-2000 / amber 2000-4000 / red 4000+
 */
export function ThroughputGauge({
  eventsPerSecond,
  maxValue = 5000,
}: ThroughputGaugeProps) {
  const safeEps =
    typeof eventsPerSecond === 'number' && !isNaN(eventsPerSecond)
      ? Math.max(0, eventsPerSecond)
      : 0;

  const needleDeg = useMemo(
    () => valueToDeg(safeEps, maxValue),
    [safeEps, maxValue]
  );

  // Zone boundary degrees
  const zone1End = valueToDeg(2000, maxValue); // green → amber
  const zone2End = valueToDeg(4000, maxValue); // amber → red

  // Needle tip & tail
  const tip = polarToCartesian(needleDeg, R - 10);
  const tail = polarToCartesian(needleDeg + 180, 14);

  // Active arc (filled up to current value)
  const activeColor =
    safeEps < 2000
      ? '#10b981'
      : safeEps < 4000
      ? '#f59e0b'
      : '#ef4444';

  const displayValue =
    safeEps >= 1000
      ? `${(safeEps / 1000).toFixed(1)}K`
      : Math.round(safeEps).toString();

  return (
    <div className="flex flex-col items-center">
      <svg viewBox="0 0 240 200" className="w-full max-w-[280px]">
        {/* ── Background track ── */}
        <path
          d={arcPath(MIN_ANGLE, MAX_ANGLE, R)}
          fill="none"
          stroke="#1e293b"
          strokeWidth="14"
          strokeLinecap="round"
        />

        {/* ── Zone arcs (static coloured track) ── */}
        <path
          d={arcPath(MIN_ANGLE, zone1End, R)}
          fill="none"
          stroke="#065f46"
          strokeWidth="14"
          strokeLinecap="butt"
          opacity="0.5"
        />
        <path
          d={arcPath(zone1End, zone2End, R)}
          fill="none"
          stroke="#b45309"
          strokeWidth="14"
          strokeLinecap="butt"
          opacity="0.5"
        />
        <path
          d={arcPath(zone2End, MAX_ANGLE, R)}
          fill="none"
          stroke="#b91c1c"
          strokeWidth="14"
          strokeLinecap="butt"
          opacity="0.5"
        />

        {/* ── Active progress arc ── */}
        <path
          d={arcPath(MIN_ANGLE, needleDeg, R)}
          fill="none"
          stroke={activeColor}
          strokeWidth="14"
          strokeLinecap="round"
          style={{ transition: 'all 0.6s ease-out' }}
        />

        {/* ── Tick marks ── */}
        {[0, 1000, 2000, 3000, 4000, 5000].map((v) => {
          const deg = valueToDeg(v, maxValue);
          const outer = polarToCartesian(deg, R + 8);
          const inner = polarToCartesian(deg, R - 8);
          const labelPt = polarToCartesian(deg, R + 20);
          return (
            <g key={v}>
              <line
                x1={inner.x}
                y1={inner.y}
                x2={outer.x}
                y2={outer.y}
                stroke="#475569"
                strokeWidth="1.5"
              />
              <text
                x={labelPt.x}
                y={labelPt.y}
                textAnchor="middle"
                dominantBaseline="middle"
                fontSize="8"
                fill="#64748b"
                fontFamily="monospace"
              >
                {v >= 1000 ? `${v / 1000}K` : v}
              </text>
            </g>
          );
        })}

        {/* ── Needle ── */}
        <g style={{ transition: 'all 0.6s ease-out' }}>
          <line
            x1={tail.x}
            y1={tail.y}
            x2={tip.x}
            y2={tip.y}
            stroke={activeColor}
            strokeWidth="2.5"
            strokeLinecap="round"
          />
          <circle cx={cx} cy={cy} r="6" fill={activeColor} />
          <circle cx={cx} cy={cy} r="3" fill="#0f172a" />
        </g>

        {/* ── Center value display ── */}
        <text
          x={cx}
          y={cy + 30}
          textAnchor="middle"
          fontSize="28"
          fontWeight="700"
          fill={activeColor}
          fontFamily="monospace"
          style={{ transition: 'fill 0.4s' }}
        >
          {displayValue}
        </text>
        <text
          x={cx}
          y={cy + 50}
          textAnchor="middle"
          fontSize="9"
          fill="#64748b"
          fontFamily="monospace"
          letterSpacing="2"
        >
          EVT/SEC
        </text>
      </svg>

      {/* ── Zone legend ── */}
      <div className="flex gap-4 text-[10px] font-mono mt-1">
        <span className="text-telemetrix-emerald">● Normal &lt;2K</span>
        <span className="text-telemetrix-amber">● High &lt;4K</span>
        <span className="text-telemetrix-red">● Critical</span>
      </div>
    </div>
  );
}
