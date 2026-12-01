import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Bell, CheckCheck, X } from 'lucide-react'
import { getNotifications, syncNotifications, markNotificationRead, markAllNotificationsRead, dismissNotification } from '../api'
import { getCurrentMeetingUser } from '../meetingApi'

export default function ActivityCenterPage() {
  const navigate = useNavigate()
  const meetingUser = getCurrentMeetingUser()
  const accountKey = meetingUser?.email || meetingUser?.id?.toString() || 'default'
  const [items, setItems] = useState([])
  const [unreadCount, setUnreadCount] = useState(0)

  const load = async () => {
    try {
      await syncNotifications(accountKey)
      const { data } = await getNotifications(accountKey)
      setItems(data.items || [])
      setUnreadCount(data.unread_count || 0)
    } catch (error) { console.error('Activity sync failed', error) }
  }

  useEffect(() => { load(); const timer = setInterval(load, 60000); return () => clearInterval(timer) }, [accountKey])

  const openItem = async (item) => {
    if (!item.is_read) await markNotificationRead(item.id)
    setItems((current) => current.map((row) => row.id === item.id ? { ...row, is_read: true } : row))
    setUnreadCount((count) => Math.max(0, count - (item.is_read ? 0 : 1)))
    if (item.related_path) navigate(item.related_path)
  }

  const dismiss = async (event, item) => {
    event.stopPropagation()
    await dismissNotification(item.id)
    setItems((current) => current.filter((row) => row.id !== item.id))
    if (!item.is_read) setUnreadCount((count) => Math.max(0, count - 1))
  }

  const markAll = async () => {
    await markAllNotificationsRead(accountKey)
    setItems((current) => current.map((item) => ({ ...item, is_read: true })))
    setUnreadCount(0)
  }

  return (
    <div className="activity-page">
      <div className="activity-header"><div><p className="eyebrow">Notifications</p><h2>Activity Center</h2></div>
        <button className="secondary-btn" onClick={markAll} disabled={!unreadCount}><CheckCheck size={16}/>Mark all as read</button>
      </div>
      <div className="activity-list">
        {items.length === 0 ? <div className="settings-card empty-state"><Bell size={24}/><strong>No recent activity</strong><span>Notifications appear here when real tasks or meetings are created.</span></div> : items.map((item) => (
          <article key={item.id} className={`activity-item ${item.is_read ? '' : 'unread'} ${item.activity_type === 'overdue_task' ? 'overdue' : ''}`} onClick={() => openItem(item)}>
            <div className="activity-icon"><Bell size={18}/></div>
            <div className="activity-content">
              <div className="activity-title-row"><h3>{item.title}</h3>{item.priority && <span className={`priority-pill ${String(item.priority).toLowerCase()}`}>{item.priority}</span>}</div>
              <p>{item.description}</p>
              <div className="activity-meta">
                <span>{item.owner ? `Assigned to: ${item.owner}` : 'Workforce update'}</span>
                <span>Status: {item.status || 'Pending'}</span>
                {item.due_at && <strong>Due: {new Date(item.due_at).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })}</strong>}
              </div>
            </div>
            <button className="icon-btn sm" title="Dismiss" onClick={(event) => dismiss(event, item)}><X size={15}/></button>
          </article>
        ))}
      </div>
    </div>
  )
}
