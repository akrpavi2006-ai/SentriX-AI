import React, { useEffect, useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import {
  Activity,
  AlertOctagon,
  Bot,
  FileText,
  FlaskConical,
  GitBranch,
  LayoutDashboard,
  Menu,
  SearchCode,
  Settings,
  Shield,
  X,
} from 'lucide-react';
import { sentrixApi } from '../api/client';
import { ReadOnlyBadge, SourceBadge, StatusDot } from './ui';
import { formatTimeShort } from '../utils/format';

const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/monitoring', label: 'Live Monitoring', icon: Activity },
  { to: '/anomalies', label: 'Anomaly Detection', icon: AlertOctagon },
  { to: '/investigations', label: 'Investigation Center', icon: SearchCode },
  { to: '/rca', label: 'Root Cause Analysis', icon: GitBranch },
  { to: '/agents', label: 'AI Agents', icon: Bot },
  { to: '/simulator', label: 'Incident Simulator', icon: FlaskConical },
  { to: '/reports', label: 'Reports & History', icon: FileText },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export default function Layout() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [backendOk, setBackendOk] = useState(true);
  const [simStatus, setSimStatus] = useState({ active: false, scenario: null });
  const [lastCheck, setLastCheck] = useState(null);

  useEffect(() => {
    let active = true;
    const poll = async () => {
      try {
        const [h, s] = await Promise.all([sentrixApi.getHealth(), sentrixApi.getSimulationStatus()]);
        if (!active) return;
        setBackendOk(h?.status === 'healthy');
        setSimStatus({ active: Boolean(s?.active), scenario: s?.scenario || null });
        setLastCheck(new Date().toISOString());
      } catch {
        if (!active) return;
        setBackendOk(false);
      }
    };
    poll();
    const timer = setInterval(poll, 8000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);

  const navContent = (
    <div className="flex flex-col h-full bg-navy-900 border-r border-navy-700/70">
      <div className="px-5 py-5 border-b border-navy-700/70 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-lg bg-gradient-to-br from-cyan-500/25 to-blue-600/30 border border-cyan-500/40 flex items-center justify-center text-cyan-300">
            <Shield className="w-5 h-5" />
          </div>
          <div>
            <div className="text-base font-bold text-white tracking-tight">SentriX AI</div>
            <div className="text-[11px] uppercase tracking-wider text-cyan-400/90 mt-0.5">Detect. Investigate. Diagnose.</div>
          </div>
        </div>
        <button
          className="lg:hidden p-1 text-slate-400 hover:text-white"
          onClick={() => setSidebarOpen(false)}
          aria-label="Close navigation menu"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-5 space-y-1.5" aria-label="Primary navigation">
        {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={() => setSidebarOpen(false)}
            className={({ isActive }) =>
              `flex items-center gap-3 px-3.5 py-2.5 rounded-lg text-[15px] font-medium transition-colors ${
                isActive
                  ? 'bg-cyan-500/15 text-cyan-200 border border-cyan-500/30'
                  : 'text-slate-300 hover:text-white hover:bg-navy-800/80 border border-transparent'
              }`
            }
          >
            <Icon className="w-[18px] h-[18px] shrink-0" />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>

      <div className="p-4 border-t border-navy-700/70 space-y-3 text-[13px]">
        <div className="flex items-center justify-between">
          <StatusDot ok={backendOk} label={backendOk ? 'API Connected' : 'API Offline'} />
          <span className="font-mono text-[11px] text-slate-400">{lastCheck ? formatTimeShort(lastCheck) : '—'}</span>
        </div>
        <div className="flex items-center justify-between">
          <span className="text-slate-300">Access Mode</span>
          <ReadOnlyBadge />
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-navy-950 text-slate-100">
      {/* Desktop sidebar */}
      <aside className="hidden lg:block lg:w-[272px] shrink-0 sticky top-0 h-screen">{navContent}</aside>

      {/* Mobile sidebar drawer */}
      {sidebarOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-black/60" onClick={() => setSidebarOpen(false)} />
          <aside className="relative w-[272px] max-w-[84vw] h-full z-10">{navContent}</aside>
        </div>
      )}

      {/* Main area */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-30 min-h-[3.75rem] py-2.5 px-4 lg:px-6 bg-navy-900/90 backdrop-blur border-b border-navy-700/70 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <button
              className="lg:hidden p-1.5 rounded-lg bg-navy-800 border border-navy-700 text-slate-300"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open navigation menu"
            >
              <Menu className="w-4 h-4" />
            </button>
            <div className="text-sm font-medium text-slate-300 hidden sm:block">
              Autonomous System Intelligence Platform
            </div>
          </div>

          <div className="flex items-center gap-3">
            {simStatus.active ? (
              <div className="flex items-center gap-2 px-3 py-1 rounded-full bg-fuchsia-500/15 border border-fuchsia-500/40 text-fuchsia-200 text-xs">
                <SourceBadge source="SIMULATED" />
                <span className="font-medium hidden sm:inline">Scenario: {simStatus.scenario}</span>
              </div>
            ) : (
              <SourceBadge source="REAL" />
            )}
            <ReadOnlyBadge />
          </div>
        </header>

        {simStatus.active && (
          <div className="bg-fuchsia-500/10 border-b border-fuchsia-500/30 px-4 lg:px-6 py-2.5 text-[13px] text-fuchsia-200 flex items-center justify-between gap-2">
            <span>
              <strong>Controlled Simulation Active:</strong> Scenario <code>{simStatus.scenario}</code> is generating
              isolated synthetic metrics and logs. Real host OS and external services are untouched.
            </span>
          </div>
        )}

        <main className="flex-1 w-full min-w-0 p-5 sm:p-6 lg:p-7">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
