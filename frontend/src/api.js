import axios from 'axios'


// Vite proxies /api to http://127.0.0.1:8002
const api = axios.create({
  baseURL: '/api',
  timeout: 30000,
})

// ============================================================
// Dashboard
// ============================================================

export const getSummary = (date) => {
  return api.get('/summary', {
    params: date ? { date } : {},
  })
}

export const getChartData = (days = 14) => {
  return api.get('/chart-data', {
    params: { days },
  })
}

export const getStatusDistribution = (date) => {
  return api.get('/status-distribution', {
    params: date ? { date } : {},
  })
}

// ============================================================
// Employees
// ============================================================

export const getEmployees = (params = {}) => {
  return api.get('/employees', { params })
}

export const getEmployeeDetail = (empId) => {
  return api.get(`/employees/${encodeURIComponent(empId)}`)
}

export const createEmployee = (data) => {
  return api.post('/employees', data)
}

export const updateEmployee = (empId, data) => {
  return api.put(`/employees/${encodeURIComponent(empId)}`, data)
}

export const deleteEmployee = (empId) => {
  return api.delete(`/employees/${encodeURIComponent(empId)}`)
}

// ============================================================
// Attendance
// ============================================================

export const getAttendance = (params = {}) => {
  return api.get('/attendance', { params })
}

export const createAttendance = (data) => {
  return api.post('/attendance', data)
}

export const updateAttendance = (recordId, data) => {
  return api.put(`/attendance/${recordId}`, data)
}

export const deleteAttendance = (recordId) => {
  return api.delete(`/attendance/${recordId}`)
}

// ============================================================
// Excel Upload
// ============================================================

export const uploadFile = (file, onUploadProgress, selection = 'both') => {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('selection', selection)

  return api.post('/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    onUploadProgress,
  })
}

// ============================================================
// Upload History
// ============================================================

export const getUploadHistory = () => {
  return api.get('/uploads/history')
}

// ============================================================
// RESET (backend supports both POST and DELETE /api/reset)
// ============================================================

export const resetAllData = () => {
  return api.post('/reset')
}

// ============================================================
// Analytics (filters, graphs, daily records, working hours)
// ============================================================

export const getAnalyticsFilters = () => {
  return api.get('/analytics/filters')
}

export const getAttendanceGraph = (params = {}) => {
  return api.get('/analytics/attendance-graph', { params })
}

export const getDailyRecords = (params = {}) => {
  return api.get('/analytics/daily-records', { params })
}

export const getWorkingHours = (params = {}) => {
  return api.get('/analytics/working-hours', { params })
}

// ============================================================
// Settings, Activity, and Outlook
// ============================================================
export const getProfile = (accountKey = 'default') => api.get('/profile', { params: { account_key: accountKey } })
export const updateProfile = (accountKey, data) => api.put('/profile', data, { params: { account_key: accountKey } })
export const getNotifications = (accountKey = 'default') => api.get('/notifications', { params: { account_key: accountKey } })
export const syncNotifications = (accountKey = 'default') => api.post('/notifications/sync', null, { params: { account_key: accountKey } })
export const markNotificationRead = (id) => api.post(`/notifications/${id}/read`)
export const markAllNotificationsRead = (accountKey = 'default') => api.post('/notifications/read-all', null, { params: { account_key: accountKey } })
export const dismissNotification = (id) => api.post(`/notifications/${id}/dismiss`)
export const getOutlookStatus = (accountKey = 'default') => api.get('/outlook/status', { params: { account_key: accountKey } })
export const startOutlookConnect = (accountKey = 'default') => api.get('/outlook/connect', { params: { account_key: accountKey } })
export const getOutlookEvents = (start, end, accountKey = 'default', refresh = false) => api.get('/outlook/events', { params: { start, end, account_key: accountKey, refresh } })
export const disconnectOutlook = (accountKey = 'default') => api.post('/outlook/disconnect', null, { params: { account_key: accountKey } })
export const createOutlookEvent = (accountKey, data) => api.post('/outlook/create-event', data, { params: { account_key: accountKey } })

export const downloadEmployeeReport = (empId, startDate, endDate) => {
  const params = {}
  if (startDate) params.start_date = startDate
  if (endDate) params.end_date = endDate
  return api.get(`/employees/${encodeURIComponent(empId)}/report/pdf`, { params, responseType: 'blob' })
}

// ============================================================
// Monthly employee feedback tasks
// ============================================================
export const getFeedbackEmployees = () => api.get('/feedback/employees')
export const getFeedbackTasks = (month) => api.get('/feedback/tasks', { params: { month } })
export const createFeedbackTask = (data) => api.post('/feedback/tasks', data)
export const updateFeedbackTask = (taskId, data) => api.put(`/feedback/tasks/${taskId}`, data)
export const deleteFeedbackTask = (taskId) => api.delete(`/feedback/tasks/${taskId}`)

export default api