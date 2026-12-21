import axios from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 45000,
  headers: {
    'Content-Type': 'application/json',
  },
});

export function extractErrorMessage(err) {
  if (err?.response?.data?.detail) {
    return typeof err.response.data.detail === 'string'
      ? err.response.data.detail
      : JSON.stringify(err.response.data.detail);
  }
  if (err?.message) return err.message;
  return 'Unable to reach SentriX AI backend API.';
}

export const sentrixApi = {
  getBaseUrl: () => API_BASE_URL,

  // Health & Info
  getHealth: () => apiClient.get('/health').then((r) => r.data),
  getInfo: () => apiClient.get('/api/info').then((r) => r.data),

  // Metrics & Logs
  getCurrentMetrics: () => apiClient.get('/api/metrics/current').then((r) => r.data),
  getMetricsHistory: (range = '15m', limit) =>
    apiClient.get('/api/metrics/history', { params: { range, ...(limit ? { limit } : {}) } }).then((r) => r.data),
  queryPrometheus: (query = 'up') =>
    apiClient.get('/api/metrics/prometheus', { params: { query } }).then((r) => r.data),
  getLogs: (params = {}) => apiClient.get('/api/logs', { params }).then((r) => r.data),

  // Anomalies & Incidents
  getAnomalies: (params = {}) => apiClient.get('/api/anomalies', { params }).then((r) => r.data),
  getAnomalyById: (id) => apiClient.get(`/api/anomalies/${encodeURIComponent(id)}`).then((r) => r.data),
  getIncidents: () => apiClient.get('/api/incidents').then((r) => r.data),
  getIncidentById: (id) => apiClient.get(`/api/incidents/${encodeURIComponent(id)}`).then((r) => r.data),

  // Isolated Simulation
  getSimulationStatus: () => apiClient.get('/api/simulation/status').then((r) => r.data),
  startSimulation: (payload) => apiClient.post('/api/simulation/start', payload).then((r) => r.data),
  stopSimulation: () => apiClient.post('/api/simulation/stop').then((r) => r.data),

  // Multi-Agent Investigations & Audit
  startInvestigation: (payload = {}) => apiClient.post('/api/investigations/start', payload).then((r) => r.data),
  getInvestigations: () => apiClient.get('/api/investigations').then((r) => r.data),
  getInvestigationById: (id) => apiClient.get(`/api/investigations/${encodeURIComponent(id)}`).then((r) => r.data),
  getInvestigationTimeline: (id) =>
    apiClient.get(`/api/investigations/${encodeURIComponent(id)}/timeline`).then((r) => r.data),
  getAgentsStatus: () => apiClient.get('/api/agents/status').then((r) => r.data),
  getAuditLogs: (limit = 100) => apiClient.get('/api/audit-logs', { params: { limit } }).then((r) => r.data),

  // Reports
  getReports: () => apiClient.get('/api/reports').then((r) => r.data),
  getReportById: (id) => apiClient.get(`/api/reports/${encodeURIComponent(id)}`).then((r) => r.data),
};
