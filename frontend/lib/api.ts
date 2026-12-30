import axios from 'axios'

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:3002/api'

export const api = axios.create({
  baseURL: API_BASE,
  headers: {
    'Content-Type': 'application/json',
  },
})

// Add token to requests if available
api.interceptors.request.use((config) => {
  if (globalThis.window !== undefined) {
    const token = localStorage.getItem('aegis_token')
    if (token) {
      config.headers.Authorization = `Bearer ${token}`
    }
  }
  return config
})

// An expired or deactivated session goes back to sign-in
api.interceptors.response.use(undefined, (error) => {
  if (error.response?.status === 401 && !error.config?.url?.startsWith('/auth/login')) {
    localStorage.removeItem('aegis_token')
    localStorage.removeItem('aegis_user')
    globalThis.location.assign('/login')
  }
  if (error.response?.data?.detail === 'Set up two-step sign-in to continue' && globalThis.location.pathname !== '/account') globalThis.location.assign('/account')
  return Promise.reject(error)
})

export const errorText = (err: any, fallback: string): string => {
  const detail = err?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return detail.map((d) => `${d.loc?.at(-1)}: ${d.msg}`).join('. ')
  return err?.response ? fallback : 'The AEGIS API is not reachable. Check that ./start.sh is running.'
}

// Auth API
export const authAPI = {
  login: (username: string, password: string, code = '') => {
    const formData = new FormData()
    formData.append('username', username)
    formData.append('password', password)
    formData.append('code', code)
    return api.post('/auth/login', formData, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    })
  },
  register: (data: any) => api.post('/auth/register', data),
  changePassword: (current_password: string, new_password: string) => api.post('/auth/password', { current_password, new_password }),
  twoStep: () => api.get('/auth/two-step'),
  setUpTwoStep: (password: string) => api.post('/auth/two-step/setup', { password }),
  turnOnTwoStep: (code: string) => api.post('/auth/two-step/on', { code }),
  turnOffTwoStep: (password: string, code: string) => api.post('/auth/two-step/off', { password, code }),
}

// Cases API
export const casesAPI = {
  list: () => api.get('/cases/'),
  get: (id: number) => api.get(`/cases/${id}`),
  create: (data: any) => api.post('/cases/', data),
  take: (id: number) => api.post(`/cases/${id}/take`),
  customers: () => api.get('/cases/customers'),
  analyze: (id: number) => api.get(`/risk/analyze/${id}`),
}

// SAR API
export const sarAPI = {
  list: () => api.get('/sar/'),
  get: (id: number) => api.get(`/sar/${id}`),
  generate: (caseId: number) => api.post('/sar/generate', { case_id: caseId }),
  revise: (id: number, narrative: string) => api.post(`/sar/${id}/revise`, { narrative }),
  decide: (id: number, decision: string, note: string) => api.post(`/sar/${id}/decision`, { decision, note }),
  package: (id: number) => api.get(`/sar/${id}/package`, { responseType: 'blob' }),
}

export const DECISIONS: Record<string, string> = {
  pending: 'Waiting for approval', approved: 'Approved', returned: 'Sent back', rejected: 'Rejected', replaced: 'Replaced by a newer version',
}

// Approvals API
export const approvalsAPI = {
  inbox: () => api.get('/approvals/'),
  clearError: () => api.post('/approvals/clear-error'),
  answerCheck: (id: number, agree: boolean) => api.post(`/approvals/spot-checks/${id}`, { agree }),
  answerSanctions: (ids: number[], same: boolean) => api.post('/approvals/sanctions', { ids, same }),
}

// Dashboard API
export const dashboardAPI = {
  metrics: () => api.get('/dashboard/metrics'),
}

// Audit API
export const auditAPI = {
  list: () => api.get('/audit/'),
}

// Admin API
export const adminAPI = {
  listUsers: () => api.get('/admin/users'),
  setActive: (userId: number, active: boolean) => api.post(`/admin/users/${userId}/${active ? 'activate' : 'deactivate'}`),
  resetPassword: (userId: number, new_password: string) => api.post(`/admin/users/${userId}/password`, { new_password }),
  resetTwoStep: (userId: number) => api.post(`/admin/users/${userId}/two-step-reset`),
}
