import React, { useEffect, useRef, useState } from 'react';
import { dec1, fmt } from './ui.jsx';

// Charts drawn for this data in plain SVG. The only arithmetic here is layout: turning a value
// from site.json into a pixel position. No figure is worked out.

function useWidth(fallback = 640) {
  const ref = useRef(null);
  const [width, setWidth] = useState(fallback);
  useEffect(() => {
    if (!ref.current) return undefined;
    const ro = new ResizeObserver(([e]) => setWidth(Math.max(240, Math.round(e.contentRect.width))));
    ro.observe(ref.current);
    return () => ro.disconnect();
  }, []);
  return [ref, width];
}

// Three to five round gridlines from zero up to the top of the data.
function ticks(max) {
  const raw = max / 4;
  const mag = 10 ** Math.floor(Math.log10(raw || 1));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? raw;
  const out = [];
  for (let t = 0; t <= max + step * 0.001; t += step) out.push(t);
  if (out[out.length - 1] < max) out.push(out[out.length - 1] + step);
  return out;
}

/** Vertical bars. `tone(d)` returns '' or a class (hl, ok, ink) for the bar that argues. */
export function Columns({ data, value, label, tone, height = 200, ariaLabel, tickEvery = 1, showValues = false }) {
  const [ref, width] = useWidth();
  const pad = { t: showValues ? 20 : 8, r: 0, b: 24, l: 36 };
  const grid = ticks(Math.max(...data.map(value)));
  const top = grid[grid.length - 1];
  const innerW = width - pad.l - pad.r;
  const innerH = height - pad.t - pad.b;
  const slot = innerW / data.length;
  const barW = Math.min(24, Math.max(4, slot - Math.max(2, slot * 0.25)));
  const y = (v) => pad.t + innerH - (v / top) * innerH;
  // Never more labels than fit: one per 44px at least.
  const every = Math.max(tickEvery, Math.ceil(data.length / Math.max(1, Math.floor(innerW / 44))));
  return (
    <div className="chart" ref={ref}>
      <svg width={width} height={height} role="img" aria-label={ariaLabel}>
        <g className="grid">
          {grid.map((g) => <line key={g} x1={pad.l} x2={width} y1={y(g)} y2={y(g)} />)}
        </g>
        {grid.map((g) => <text key={g} className="axis" x={pad.l - 8} y={y(g) + 4} textAnchor="end">{fmt(g)}</text>)}
        {data.map((d, i) => {
          const x = pad.l + slot * i + (slot - barW) / 2;
          const v = value(d);
          return (
            <g key={i}>
              <rect className={`bar grow-y ${tone ? tone(d) : ''}`} style={{ '--i': i }} x={x} y={y(v)} width={barW} height={Math.max(0, y(0) - y(v))} rx={2} data-tip={`${label(d)}: ${fmt(v)}`} />
              {showValues && <text className="val fade" x={x + barW / 2} y={y(v) - 6} textAnchor="middle">{fmt(v)}</text>}
              {i % every === 0 && <text className="axis" x={x + barW / 2} y={height - 6} textAnchor="middle">{label(d)}</text>}
            </g>
          );
        })}
      </svg>
    </div>
  );
}

/** Horizontal bars with the value at the end: two to five values compared. */
export function Bars({ rows, ariaLabel }) {
  const [ref, width] = useWidth();
  const labelW = Math.min(150, width * 0.38);
  const valueW = 48;
  const rowH = 36;
  const max = Math.max(...rows.map((r) => r.value));
  const scale = (v) => ((width - labelW - valueW) * v) / max;
  return (
    <div className="chart" ref={ref}>
      <svg width={width} height={rows.length * rowH} role="img" aria-label={ariaLabel}>
        {rows.map((r, i) => (
          <g key={r.label} transform={`translate(0 ${i * rowH})`}>
            <text className="axis" x={0} y={rowH / 2 + 4} style={{ fontSize: 13 }}>{r.label}</text>
            <rect className={`bar grow-x ${r.tone || ''}`} style={{ '--i': i * 3 }} x={labelW} y={rowH / 2 - 10} width={Math.max(2, scale(r.value))} height={20} rx={2} data-tip={`${r.label}: ${fmt(r.value)}`} />
            <text className="val fade" style={{ '--i': i * 3 + 4 }} x={labelW + scale(r.value) + 8} y={rowH / 2 + 4}>{fmt(r.value)}</text>
          </g>
        ))}
      </svg>
    </div>
  );
}

/** 100% stacked horizontal bars: parts of a whole. Each part's value is already a % from site.json. */
export function Stack({ rows, ariaLabel }) {
  const [ref, width] = useWidth();
  const labelW = Math.min(110, width * 0.3);
  const rowH = 44;
  const inner = width - labelW;
  return (
    <div className="chart" ref={ref}>
      <svg width={width} height={rows.length * rowH} role="img" aria-label={ariaLabel}>
        {rows.map((r, i) => {
          let x = labelW;
          let n = i * r.parts.length;
          return (
            <g key={r.label} transform={`translate(0 ${i * rowH})`}>
              <text className="axis" x={0} y={rowH / 2 + 4} style={{ fontSize: 13 }}>{r.label}</text>
              {r.parts.map((p) => {
                const w = (inner * p.value) / 100;
                const at = x;
                x += w;
                return (
                  <g key={p.key}>
                    <rect className={`${p.cls} grow-x`} style={{ '--i': n++ }} x={at} y={rowH / 2 - 14} width={Math.max(0, w - 1)} height={28} data-tip={`${r.label}\n${p.key}: ${typeof p.value === 'number' ? p.value.toFixed(1) : p.value}%`} />
                    {w > 44 && <text className={`seg-label fade ${p.dark ? "dark" : ""}`} x={at + w / 2} y={rowH / 2 + 4} textAnchor="middle">{`${typeof p.value === 'number' ? p.value.toFixed(1) : p.value}%`}</text>}
                  </g>
                );
              })}
            </g>
          );
        })}
      </svg>
    </div>
  );
}

/** Lines over time. One series leads in the accent; the rest stay neutral. Hover or tap reads a period. */
export function Lines({ periods, series, lead, height = 280, ariaLabel }) {
  const [ref, width] = useWidth();
  const [at, setAt] = useState(null);
  const pad = { t: 12, r: 12, b: 28, l: 36 };
  const all = series.flatMap((s) => s.values).filter((v) => typeof v === 'number');
  const lo = Math.floor(Math.min(0, ...all) / 5) * 5;
  const grid = ticks(Math.max(...all) - lo).map((t) => t + lo);
  const min = grid[0];
  const max = grid[grid.length - 1];
  const innerW = width - pad.l - pad.r;
  const innerH = height - pad.t - pad.b;
  const x = (i) => pad.l + (periods.length === 1 ? innerW / 2 : (innerW * i) / (periods.length - 1));
  const y = (v) => pad.t + innerH - ((v - min) / (max - min)) * innerH;
  const path = (values) => values.reduce((d, v, i) => (typeof v !== 'number' ? d : `${d}${d && typeof values[i - 1] === 'number' ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`), '');
  const every = Math.ceil(periods.length / Math.max(2, Math.floor(innerW / 70)));
  const pick = (e) => {
    const box = e.currentTarget.getBoundingClientRect();
    const i = Math.round(((e.clientX - box.left - pad.l) / innerW) * (periods.length - 1));
    setAt(Math.min(periods.length - 1, Math.max(0, i)));
  };
  const ordered = [...series.filter((s) => s.name !== lead), ...series.filter((s) => s.name === lead)];
  return (
    <div className="chart" ref={ref}>
      <svg width={width} height={height} role="img" aria-label={ariaLabel} onPointerMove={pick} onPointerDown={pick} onPointerLeave={(e) => { if (e.pointerType === 'mouse') setAt(null); }}
        data-tip={at === null ? undefined : [periods[at], ...[...series].filter((s) => typeof s.values[at] === 'number').sort((a, b) => (a.name === lead ? -1 : b.name === lead ? 1 : b.values[at] - a.values[at])).map((s) => `${s.name}: ${dec1(s.values[at])}`)].join('\n')}>
        <g className="grid">{grid.map((g) => <line key={g} x1={pad.l} x2={width - pad.r} y1={y(g)} y2={y(g)} className={g === 0 ? 'zero' : ''} />)}</g>
        {grid.map((g) => <text key={g} className="axis" x={pad.l - 8} y={y(g) + 4} textAnchor="end">{fmt(g)}</text>)}
        {periods.map((p, i) => ((i % every === 0 && periods.length - 1 - i >= every) || i === periods.length - 1) && (
          <text key={p} className="axis" x={x(i)} y={height - 8} textAnchor={i === 0 ? 'start' : i === periods.length - 1 ? 'end' : 'middle'}>{p}</text>
        ))}
        {at !== null && <line className="cursor" x1={x(at)} x2={x(at)} y1={pad.t} y2={pad.t + innerH} />}
        {ordered.map((s) => (
          <path key={s.name} d={path(s.values)} pathLength={1} className={`line draw ${s.name === lead ? 'lead' : lead ? 'dim' : ''}`} />
        ))}
        {at !== null && series.filter((s) => s.name === lead && typeof s.values[at] === 'number').map((s) => (
          <circle key={s.name} className="dot" cx={x(at)} cy={y(s.values[at])} r={4} />
        ))}
      </svg>
      <p className="readout" aria-live="polite">
        {at === null ? 'Point at the chart to read a period.' : `${periods[at]}: ${series.map((s) => `${s.name} ${dec1(s.values[at])}`).join(', ')}`}
      </p>
    </div>
  );
}
