/**
 * Single axios instance. The API base URL comes from the environment
 * (spec section 43 rule 9) - never hardcoded.
 */
import axios from 'axios'

const TOKEN_KEY = 'tuip_token'

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api',
  timeout: 60000,
  headers: { 'Content-Type': 'application/json' },
})

export const getToken = () => sessionStorage.getItem(TOKEN_KEY)
export const setToken = (t) =>
  t ? sessionStorage.setItem(TOKEN_KEY, t) : sessionStorage.removeItem(TOKEN_KEY)

api.interceptors.request.use((config) => {
  const token = getToken()
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

/**
 * Normalise every backend error into a readable string so pages never render
 * "[object Object]" or a raw stack trace.
 */
export function readError(error) {
  if (!error) return 'Something went wrong.'
  if (error.code === 'ECONNABORTED') return 'The request timed out. Please try again.'
  const data = error.response?.data
  if (!data) {
    return error.request
      ? 'Cannot reach the server. Check that the backend is running.'
      : error.message || 'Something went wrong.'
  }
  if (Array.isArray(data.errors) && data.errors.length) {
    return data.errors.map((e) => `${e.field}: ${e.message}`).join(' · ')
  }
  if (typeof data.detail === 'string') return data.detail
  if (Array.isArray(data.detail)) {
    return data.detail.map((d) => d.msg || JSON.stringify(d)).join(' · ')
  }
  return error.message || 'Something went wrong.'
}

api.interceptors.response.use(
  (r) => r,
  (error) => {
    // A 401 anywhere means the session is gone - drop the token so the router
    // sends the user back to the login screen instead of looping on failures.
    if (error.response?.status === 401 && !error.config?.url?.includes('/auth/login')) {
      setToken(null)
      if (!window.location.pathname.startsWith('/login')) window.location.href = '/login'
    }
    return Promise.reject(error)
  },
)

/** Endpoint map - every page imports from here rather than typing URLs. */
export const endpoints = {
  login: (body) => api.post('/auth/login', body),
  me: () => api.get('/auth/me'),
  logout: () => api.post('/auth/logout'),

  dashboardSummary: () => api.get('/dashboard/summary'),
  priorityDistribution: () => api.get('/dashboard/priority-distribution'),
  probabilityDistribution: () => api.get('/dashboard/probability-distribution'),
  dashboardSegments: () => api.get('/dashboard/segments'),
  engagementTrack: () => api.get('/dashboard/engagement-track'),
  dashboardOffers: () => api.get('/dashboard/offers'),
  outreachStatus: () => api.get('/dashboard/outreach-status'),
  activity: (days = 30) => api.get('/dashboard/activity', { params: { days } }),

  customers: (params) => api.get('/customers', { params }),
  queue: (params) => api.get('/customers/queue', { params }),
  customer: (id) => api.get(`/customers/${id}`),
  updateCustomerStatus: (id, outreach_status) =>
    api.patch(`/customers/${id}`, { outreach_status }),
  filterOptions: () => api.get('/customers/filters'),
  assign: (body) => api.post('/customers/assign', body),
  assignUploadBatch: (body) => api.post('/customers/assign-batch', body),

  predict: (body) => api.post('/predict', body),
  predictStored: (id, refresh = false) =>
    api.get(`/predict/customer/${id}`, { params: { refresh } }),
  simulate: (body) => api.post('/predict/simulate', body),

  recordOutreach: (body) => api.post('/outreach', body),
  outreachFor: (id) => api.get(`/outreach/${id}`),
  dueFollowups: (daysAhead = 14) =>
    api.get('/outreach/followups/due', { params: { days_ahead: daysAhead } }),
  completeFollowup: (id) => api.post(`/outreach/followups/${id}/complete`),
  teamPerformance: () => api.get('/outreach/performance/team'),

  uploadPreview: (formData) =>
    api.post('/data/upload/preview', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 180000,
    }),
  uploadProcess: (token) =>
    api.post('/data/upload/process', null, {
      params: { upload_token: token },
      timeout: 300000,
    }),
  dataQuality: () => api.get('/data/quality'),

  modelStatus: () => api.get('/model/status'),
  modelMetrics: () => api.get('/model/metrics'),
  modelVersions: () => api.get('/model/versions'),
  activateVersion: (id) => api.post(`/model/versions/${id}/activate`),
  reloadModel: () => api.post('/model/reload'),
  globalExplain: () => api.get('/model/explain'),

  segments: () => api.get('/segments'),
  offerCatalog: () => api.get('/recommendations'),
  alerts: () => api.get('/alerts'),
  reportSummary: () => api.get('/reports/summary'),
  reports: () => api.get('/reports'),
  generateReport: (body) => api.post('/reports/generate', body),
  reportSchedule: () => api.get('/reports/schedule/config'),

  users: () => api.get('/users'),
  employees: () => api.get('/users/employees'),
  createUser: (body) => api.post('/users', body),
  setUserStatus: (id, isActive) =>
    api.patch(`/users/${id}/status`, null, { params: { is_active: isActive } }),
  audit: (params) => api.get('/audit', { params }),
  rules: () => api.get('/settings/rules'),
  updateRule: (body) => api.put('/settings/rules', body),
}

/** Authenticated file download (blobs need the bearer header too). */
export async function downloadFile(url, filename) {
  const response = await api.get(url, { responseType: 'blob', timeout: 120000 })
  const href = URL.createObjectURL(new Blob([response.data]))
  const a = document.createElement('a')
  a.href = href
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(href)
}
