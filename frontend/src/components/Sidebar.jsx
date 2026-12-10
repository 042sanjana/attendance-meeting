import React, { useEffect, useState } from 'react'
import { NavLink } from 'react-router-dom'
import { LayoutDashboard, Users, UploadCloud, BarChart3, Building2, ClipboardList, Mic, History, CheckSquare, CalendarRange, LogIn, UserPlus, LogOut, UserCircle2, GitBranch, Settings, Bell, MessageSquareText } from 'lucide-react'
import ResetDataButton from './ResetDataButton.jsx'
import { getNotifications, syncNotifications, getFeedbackTasks } from '../api.js'

export default function Sidebar({ onUploadClick, onReset, meetingUser = {}, onMeetingLogout, onFeedbackClick }) {
  const isLoggedIn = Boolean(meetingUser?.id || meetingUser?.email)
  const [unread, setUnread] = useState(0)
  const [feedbackPending, setFeedbackPending] = useState(0)
  const accountKey = meetingUser?.email || meetingUser?.id?.toString() || 'default'

  useEffect(() => {
    let active = true
    const load = async () => {
      try {
        await syncNotifications(accountKey)
        const { data } = await getNotifications(accountKey)
        if (active) setUnread(data.unread_count || 0)
      } catch (error) { /* unread badge remains available */ }
    }
    load()
    const timer = setInterval(load, 60000)
    return () => { active = false; clearInterval(timer) }
  }, [accountKey])

  useEffect(() => {
    let active = true
    const loadFeedback = async () => {
      try {
        const month = new Date().toISOString().slice(0, 7)
        const { data } = await getFeedbackTasks(month)
        if (active) setFeedbackPending((data || []).filter((task) => task.status !== 'Completed').length)
      } catch (error) { /* feedback badge remains available */ }
    }
    loadFeedback()
    const timer = setInterval(loadFeedback, 60000)
    return () => { active = false; clearInterval(timer) }
  }, [])

  return (
    <aside className="sidebar">
      <div className="sidebar-brand">
        <div className="brand-icon"><Building2 size={20} /></div>
        <div>
          <div className="brand-title">HR Portal</div>
          <div className="brand-subtitle">Attendance System</div>
        </div>
      </div>

      <nav className="sidebar-nav">
        <NavLink to="/" end className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}>
          <LayoutDashboard size={18} />
          <span>Dashboard</span>
        </NavLink>
        <NavLink to="/odc-tracker" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}><ClipboardList size={18} /><span>ODC Tracker</span></NavLink>
        <NavLink to="/organization-hierarchy" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}><GitBranch size={18} /><span>Hierarchy</span></NavLink>
        <button type="button" className="nav-item" onClick={onFeedbackClick}><MessageSquareText size={18} /><span>Employee Feedback</span>{feedbackPending > 0 && <span className="nav-badge">{feedbackPending}</span>}</button>
        <a className="nav-item" href="#employees-section">
          <Users size={18} />
          <span>Employees</span>
        </a>
        <a className="nav-item" href="#charts-section">
          <BarChart3 size={18} />
          <span>Analytics</span>
        </a>

        <div className="sidebar-section-label">Meeting Management</div>
        <NavLink to="/meeting-upload" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}><Mic size={18} /><span>Upload Meeting</span></NavLink>
        <NavLink to="/meeting-history" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}><History size={18} /><span>Meeting History</span></NavLink>
        <NavLink to="/meeting-tasks" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}><CheckSquare size={18} /><span>Meeting Tasks</span></NavLink>
        <NavLink to="/meeting-calendar" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}><CalendarRange size={18} /><span>Task Calendar</span></NavLink>

        <div className="sidebar-section-label">Meeting Account</div>
        {!isLoggedIn ? (
          <>
            <NavLink to="/meeting-login" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}><LogIn size={18} /><span>Login</span></NavLink>
            <NavLink to="/meeting-register" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}><UserPlus size={18} /><span>Register</span></NavLink>
          </>
        ) : (
          <>
            <div className="meeting-user-summary">
              <div className="meeting-user-avatar"><UserCircle2 size={18} /></div>
              <div className="meeting-user-meta">
                <strong>{meetingUser.name || 'Meeting User'}</strong>
                <span>{meetingUser.email || 'No email'}</span>
              </div>
            </div>
            <button type="button" className="nav-item" onClick={onMeetingLogout}>
              <LogOut size={18} />
              <span>Logout</span>
            </button>
          </>
        )}

        <button className="nav-item nav-upload" onClick={onUploadClick}>
          <UploadCloud size={18} />
          <span>Upload Excel</span>
        </button>
        <ResetDataButton onReset={onReset} className="nav-item nav-reset" />

        <div className="sidebar-section-label">Settings</div>
        <NavLink to="/activity" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}><Bell size={18} /><span>Activity Center</span>{unread > 0 && <span className="nav-badge">{unread}</span>}</NavLink>
        <NavLink to="/settings" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}><Settings size={18} /><span>Settings</span></NavLink>
      </nav>

      <div className="sidebar-footer">
        <div className="footer-card">
          <p>Need to add attendance?</p>
          <button onClick={onUploadClick}>Upload File</button>
        </div>
      </div>
    </aside>
  )
}