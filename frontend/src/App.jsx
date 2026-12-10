import React, { useState, useCallback, useEffect } from 'react'
import { Routes, Route, useNavigate, Navigate } from 'react-router-dom'
import Sidebar from './components/Sidebar.jsx'
import Topbar from './components/Topbar.jsx'
import Dashboard from './components/Dashboard.jsx'
import EmployeeDetail from './components/EmployeeDetail.jsx'
import UploadModal from './components/UploadModal.jsx'
import ODCTracker from './components/ODCTracker.jsx'
import MeetingUploadPage from './pages/MeetingUploadPage.jsx'
import MeetingHistoryPage from './pages/MeetingHistoryPage.jsx'
import MeetingTasksPage from './pages/MeetingTasksPage.jsx'
import MeetingCalendarPage from './pages/MeetingCalendarPage.jsx'
import MeetingDetailsPage from './pages/MeetingDetailsPage.jsx'
import MeetingLoginPage from './pages/MeetingLoginPage.jsx'
import MeetingRegisterPage from './pages/MeetingRegisterPage.jsx'
import OrganizationHierarchyPage from './pages/OrganizationHierarchyPage.jsx'
import SettingsPage from './pages/SettingsPage.jsx'
import ActivityCenterPage from './pages/ActivityCenterPage.jsx'
import { getCurrentMeetingUser, isMeetingAuthenticated, clearMeetingAuth } from './meetingApi.js'
import { getNotifications, syncNotifications, markNotificationRead, dismissNotification } from './api.js'
import ChatbotWidget from './components/ChatbotWidget.jsx'
import EmployeeFeedbackSidebar from './components/EmployeeFeedbackSidebar.jsx'  

function ProtectedMeetingRoute({ children }) {
  return isMeetingAuthenticated() ? children : <Navigate to="/meeting-login" replace />
}

export default function App() {
  const [uploadOpen, setUploadOpen] = useState(false)
  const [feedbackOpen, setFeedbackOpen] = useState(false)
  const [refreshKey, setRefreshKey] = useState(0)
  const [meetingUser, setMeetingUser] = useState(() => getCurrentMeetingUser())
  const [notifications, setNotifications] = useState([])
  const [popup, setPopup] = useState(null)
  const navigate = useNavigate()

  useEffect(() => {
    const handleMeetingAuthChanged = () => setMeetingUser(getCurrentMeetingUser())
    window.addEventListener('meetingAuthChanged', handleMeetingAuthChanged)
    return () => window.removeEventListener('meetingAuthChanged', handleMeetingAuthChanged)
  }, [])

  useEffect(() => {
    const fetchNotifications = async () => {
      const data = await getNotifications()
      setNotifications(data)
    }

    fetchNotifications()
    const intervalId = setInterval(fetchNotifications, 30000) // Poll every 30 seconds
    return () => clearInterval(intervalId)
  }, [])

  useEffect(() => {
    const accountKey = meetingUser?.email || meetingUser?.id?.toString() || 'default'
    let active = true
    const poll = async () => {
      try {
        await syncNotifications(accountKey)
        const { data } = await getNotifications(accountKey)
        if (!active) return
        const taskNotifications = (data.items || []).filter((item) =>
          item.activity_type === 'overdue_task' || item.activity_type === 'task' || item.activity_type === 'task_completed'
        )
        const overdue = taskNotifications.find((item) => !item.is_read && item.activity_type === 'overdue_task')
        const pending = taskNotifications.find((item) => !item.is_read && item.activity_type === 'task')
        const highPriority = taskNotifications.find((item) => !item.is_read && item.priority?.toLowerCase() === 'high')
        const firstUnread = (data.items || []).find((item) => !item.is_read)
        setPopup(overdue || pending || highPriority || firstUnread || null)
      } catch (error) { /* popup polling is optional */ }
    }
    poll()
    const timer = setInterval(poll, 60000)
    return () => { active = false; clearInterval(timer) }
  }, [meetingUser])

  const triggerRefresh = useCallback(() => setRefreshKey((k) => k + 1), [])

  const handleReset = useCallback(() => {
    triggerRefresh()
    navigate('/')
  }, [triggerRefresh, navigate])

  const handleMeetingLogout = useCallback(() => {
    clearMeetingAuth()
    setMeetingUser({})
    navigate('/meeting-login')
  }, [navigate])

  return (
    <div className="app-shell">
      <Sidebar
        onUploadClick={() => setUploadOpen(true)}
        onReset={handleReset}
        meetingUser={meetingUser}
        onMeetingLogout={handleMeetingLogout}
        onFeedbackClick={() => setFeedbackOpen(true)}
      />
      <div className="main-area">
        <Topbar onUploadClick={() => setUploadOpen(true)} />
        <div className="page-content">
          <Routes>
            <Route path="/" element={<Dashboard refreshKey={refreshKey} />} />
            <Route path="/employees/:empId" element={<EmployeeDetail />} />
            <Route path="/odc-tracker" element={<ODCTracker />} />
            <Route path="/organization-hierarchy" element={<OrganizationHierarchyPage />} />

            <Route path="/meeting-login" element={<MeetingLoginPage onAuthSuccess={() => setMeetingUser(getCurrentMeetingUser())} />} />
            <Route path="/meeting-register" element={<MeetingRegisterPage onAuthSuccess={() => setMeetingUser(getCurrentMeetingUser())} />} />

            <Route path="/meeting-upload" element={<ProtectedMeetingRoute><MeetingUploadPage /></ProtectedMeetingRoute>} />
            <Route path="/meeting-history" element={<ProtectedMeetingRoute><MeetingHistoryPage /></ProtectedMeetingRoute>} />
            <Route path="/meeting-tasks" element={<ProtectedMeetingRoute><MeetingTasksPage /></ProtectedMeetingRoute>} />
            <Route path="/meeting-calendar" element={<ProtectedMeetingRoute><MeetingCalendarPage /></ProtectedMeetingRoute>} />
            <Route path="/meeting/:id" element={<ProtectedMeetingRoute><MeetingDetailsPage /></ProtectedMeetingRoute>} />

            <Route path="/activity" element={<ActivityCenterPage />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Routes>
        </div>
      </div>
      {uploadOpen && (
        <UploadModal
          onClose={() => setUploadOpen(false)}
          onSuccess={() => {
            triggerRefresh()
          }}
        />
      )}
      {popup && (
        <div className="activity-popup" role="alert">
          <div className="activity-popup-main" onClick={async () => {
            await markNotificationRead(popup.id)
            if (popup.activity_type === 'feedback_reminder') setFeedbackOpen(true)
            else if (popup.related_path) navigate(popup.related_path)
            setPopup(null)
          }}>
            <strong>{popup.title}</strong>
            <span>{popup.description}</span>
            {popup.owner && <span>Assigned to: {popup.owner}</span>}
            {popup.due_at && <span>Due: {new Date(popup.due_at).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })}</span>}
            {popup.status && <span>Status: {popup.status}</span>}
            {popup.priority && <span>Priority: {popup.priority}</span>}
          </div>
          <button className="icon-btn sm" title="Dismiss" onClick={async () => { await dismissNotification(popup.id); setPopup(null) }}>×</button>
        </div>
      )}
      <ChatbotWidget />
      <EmployeeFeedbackSidebar open={feedbackOpen} onClose={() => setFeedbackOpen(false)} />
    </div>
  )
}