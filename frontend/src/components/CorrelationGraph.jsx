import React from 'react';

const NODE_STYLE = {
  suspected_cause: { fill: 'rgba(244, 63, 94, 0.16)', stroke: '#f43f5e', badge: 'SUSPECTED CAUSE' },
  symptom: { fill: 'rgba(245, 158, 11, 0.14)', stroke: '#f59e0b', badge: 'SYMPTOM' },
  service: { fill: 'rgba(34, 211, 238, 0.12)', stroke: '#22d3ee', badge: 'SERVICE' },
  metric: { fill: 'rgba(59, 130, 246, 0.14)', stroke: '#3b82f6', badge: 'METRIC' },
};

export default function CorrelationGraph({ correlation }) {
  const nodes = correlation?.nodes || [];
  const edges = correlation?.edges || [];

  if (!nodes.length) {
    return (
      <div className="rounded-lg border border-navy-700/70 bg-navy-900/50 py-10 px-4 text-center text-xs text-slate-400">
        No cross-service correlation nodes collected for this investigation.
      </div>
    );
  }

  const width = 760;
  const height = 260;
  const spacing = nodes.length > 1 ? (width - 220) / (nodes.length - 1) : 0;
  const positions = {};
  nodes.forEach((n, idx) => {
    const x = nodes.length === 1 ? width / 2 : 110 + idx * spacing;
    const y = idx % 2 === 0 ? height / 2 - 14 : height / 2 + 24;
    positions[n.id] = { x, y };
  });

  return (
    <div className="space-y-3">
      <div className="rounded-lg border border-navy-700/70 bg-navy-950/80 overflow-x-auto">
        <svg viewBox={`0 0 ${width} ${height}`} className="w-full min-w-[540px] h-64" role="img" aria-label="Evidence-based service correlation graph">
          <defs>
            <marker id="sentrix-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
              <path d="M 0 0 L 10 5 L 0 10 z" fill="#22d3ee" />
            </marker>
          </defs>

          {edges.map((e, i) => {
            const p1 = positions[e.source];
            const p2 = positions[e.target];
            if (!p1 || !p2) return null;
            const mx = (p1.x + p2.x) / 2;
            const my = (p1.y + p2.y) / 2 - 16;
            return (
              <g key={`${e.source}-${e.target}-${i}`}>
                <line
                  x1={p1.x + 80}
                  y1={p1.y}
                  x2={p2.x - 86}
                  y2={p2.y}
                  stroke="#22d3ee"
                  strokeOpacity={Math.max(0.45, e.strength || 0.7)}
                  strokeWidth="2"
                  strokeDasharray="6 3"
                  markerEnd="url(#sentrix-arrow)"
                />
                <rect x={mx - 64} y={my - 11} width="128" height="20" rx="4" fill="#0e192e" stroke="#27406b" />
                <text x={mx} y={my + 3} textAnchor="middle" fill="#67e8f9" fontSize="9.5" fontFamily="JetBrains Mono, monospace">
                  {e.relation} ({Math.round((e.strength || 0.7) * 100)}%)
                </text>
              </g>
            );
          })}

          {nodes.map((n) => {
            const pos = positions[n.id];
            const style = NODE_STYLE[n.node_type] || NODE_STYLE.service;
            return (
              <g key={n.id} transform={`translate(${pos.x - 84}, ${pos.y - 36})`}>
                <rect
                  width="168"
                  height="72"
                  rx="10"
                  fill={style.fill}
                  stroke={style.stroke}
                  strokeWidth="1.5"
                />
                <text x="84" y="20" textAnchor="middle" fill={style.stroke} fontSize="8.5" fontWeight="600" letterSpacing="0.8">
                  {style.badge}
                </text>
                <text x="84" y="39" textAnchor="middle" fill="#f1f5f9" fontSize="11.5" fontWeight="600">
                  {n.id}
                </text>
                <text x="84" y="57" textAnchor="middle" fill="#94a3b8" fontSize="10" fontFamily="JetBrains Mono, monospace">
                  {n.observed_value || n.severity}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
      {correlation?.causation_caveat && (
        <p className="text-[11px] text-slate-400 italic">{correlation.causation_caveat}</p>
      )}
    </div>
  );
}
