import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import Layout from './components/Layout';
import AgentsPage from './pages/AgentsPage';
import AnomaliesPage from './pages/AnomaliesPage';
import InvestigationCenterPage from './pages/InvestigationCenterPage';
import MonitoringPage from './pages/MonitoringPage';
import OverviewPage from './pages/OverviewPage';
import ReportsPage from './pages/ReportsPage';
import RootCausePage from './pages/RootCausePage';
import SettingsPage from './pages/SettingsPage';
import SimulatorPage from './pages/SimulatorPage';

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/monitoring" element={<MonitoringPage />} />
          <Route path="/anomalies" element={<AnomaliesPage />} />
          <Route path="/investigations" element={<InvestigationCenterPage />} />
          <Route path="/rca" element={<RootCausePage />} />
          <Route path="/agents" element={<AgentsPage />} />
          <Route path="/simulator" element={<SimulatorPage />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
