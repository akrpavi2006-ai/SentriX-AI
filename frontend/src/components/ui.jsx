import React from 'react';
import { AlertTriangle, CheckCircle2, Info, Loader2, ShieldCheck } from 'lucide-react';

const SEVERITY_STYLES = {
  Critical: 'bg-rose-500/15 text-rose-300 border-rose-500/40',
  High: 'bg-orange-500/15 text-orange-300 border-orange-500/40',
  Medium: 'bg-amber-500/15 text-amber-300 border-amber-500/40',
  Low: 'bg-sky-500/15 text-sky-300 border-sky-500/40',
  Normal: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40',
  healthy: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40',
  degraded: 'bg-amber-500/15 text-amber-300 border-amber-500/40',
  critical: 'bg-rose-500/15 text-rose-300 border-rose-500/40',
  unknown: 'bg-slate-500/15 text-slate-300 border-slate-500/40',
};

export function SeverityBadge({ level }) {
  const cls = SEVERITY_STYLES[level] || SEVERITY_STYLES.unknown;
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium border ${cls}`}>
      {level || 'Normal'}
    </span>
  );
}

export function SourceBadge({ source }) {
  const isSim = source === 'SIMULATED';
  const isProm = source === 'PROMETHEUS';
  const cls = isSim
    ? 'bg-fuchsia-500/15 text-fuchsia-300 border-fuchsia-500/40'
    : isProm
      ? 'bg-cyan-500/15 text-cyan-300 border-cyan-500/40'
      : 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35';
  return (
    <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded text-[11px] font-mono font-medium uppercase tracking-wider border ${cls}`}>
      <span className={`w-1.5 h-1.5 rounded-full ${isSim ? 'bg-fuchsia-400' : isProm ? 'bg-cyan-400' : 'bg-emerald-400'}`} />
      {source || 'REAL'}
    </span>
  );
}

export function EngineBadge({ engine }) {
  const isGemini = engine === 'GEMINI';
  return (
    <span
      className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded text-xs font-medium border ${
        isGemini
          ? 'bg-blue-500/15 text-blue-300 border-blue-500/40'
          : 'bg-amber-500/15 text-amber-300 border-amber-500/40'
      }`}
    >
      {isGemini ? 'Gemini AI' : 'Rule-Based Fallback'}
    </span>
  );
}

export function StatCard({ label, value, subtext, icon: Icon, tone = 'cyan' }) {
  const toneMap = {
    cyan: 'text-cyan-400 bg-cyan-500/10 border-cyan-500/20',
    emerald: 'text-emerald-400 bg-emerald-500/10 border-emerald-500/20',
    amber: 'text-amber-400 bg-amber-500/10 border-amber-500/20',
    rose: 'text-rose-400 bg-rose-500/10 border-rose-500/20',
    blue: 'text-blue-400 bg-blue-500/10 border-blue-500/20',
  };
  return (
    <div className="sentrix-card p-5 flex flex-col justify-between gap-2.5 transition-colors hover:border-cyan-500/40">
      <div className="flex items-start justify-between gap-2">
        <span className="text-[12.5px] font-semibold text-slate-300 uppercase tracking-wide leading-tight">{label}</span>
        {Icon && (
          <div className={`p-2 rounded-lg border shrink-0 ${toneMap[tone] || toneMap.cyan}`}>
            <Icon className="w-4 h-4" />
          </div>
        )}
      </div>
      <div className="text-3xl font-bold text-white tracking-tight">{value}</div>
      {subtext && <div className="text-[13px] text-slate-300/90 leading-snug">{subtext}</div>}
    </div>
  );
}

export function SectionCard({ title, subtitle, action, children, className = '' }) {
  return (
    <section className={`sentrix-card overflow-hidden ${className}`}>
      {(title || action) && (
        <div className="px-6 py-4 border-b border-navy-700/70 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-slate-100">{title}</h2>
            {subtitle && <p className="text-[13px] text-slate-400 mt-0.5">{subtitle}</p>}
          </div>
          {action && <div className="flex items-center gap-2">{action}</div>}
        </div>
      )}
      <div className="p-6">{children}</div>
    </section>
  );
}

export function LoadingState({ message = 'Loading live telemetry…' }) {
  return (
    <div className="flex items-center justify-center gap-2.5 py-14 text-slate-400 text-sm">
      <Loader2 className="w-5 h-5 animate-spin text-cyan-400" />
      <span>{message}</span>
    </div>
  );
}

export function ErrorBanner({ message, onRetry }) {
  return (
    <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 flex items-center justify-between gap-3 text-sm text-rose-200">
      <div className="flex items-center gap-2.5">
        <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0" />
        <span>{message}</span>
      </div>
      {onRetry && (
        <button
          onClick={onRetry}
          className="px-3 py-1 rounded bg-rose-500/20 hover:bg-rose-500/30 border border-rose-500/40 text-xs font-medium text-rose-100"
        >
          Retry
        </button>
      )}
    </div>
  );
}

export function EmptyState({ icon: Icon = Info, title, description, action }) {
  return (
    <div className="py-10 px-4 text-center flex flex-col items-center gap-2">
      <div className="p-2.5 rounded-full bg-navy-800 border border-navy-700 text-slate-400">
        <Icon className="w-5 h-5" />
      </div>
      <p className="text-sm font-medium text-slate-200">{title}</p>
      {description && <p className="text-xs text-slate-400 max-w-md">{description}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function ReadOnlyBadge() {
  return (
    <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium bg-emerald-500/10 text-emerald-300 border border-emerald-500/30">
      <ShieldCheck className="w-3.5 h-3.5" />
      READ-ONLY
    </span>
  );
}

export function StatusDot({ ok, label }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-slate-300">
      <span className={`w-2 h-2 rounded-full ${ok ? 'bg-emerald-400' : 'bg-rose-400'}`} />
      {label}
    </span>
  );
}

export function InfoCallout({ icon: Icon = CheckCircle2, title, children, tone = 'cyan' }) {
  const styles = {
    cyan: 'border-cyan-500/30 bg-cyan-500/5 text-cyan-200',
    amber: 'border-amber-500/35 bg-amber-500/10 text-amber-200',
    fuchsia: 'border-fuchsia-500/35 bg-fuchsia-500/10 text-fuchsia-200',
  };
  return (
    <div className={`rounded-lg border px-4 py-3 flex gap-3 text-xs leading-relaxed ${styles[tone] || styles.cyan}`}>
      <Icon className="w-4 h-4 shrink-0 mt-0.5" />
      <div>
        {title && <div className="font-semibold mb-0.5">{title}</div>}
        <div className="text-slate-300">{children}</div>
      </div>
    </div>
  );
}
