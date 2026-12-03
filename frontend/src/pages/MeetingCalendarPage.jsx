import { useEffect, useMemo, useState } from 'react'
import { ChevronLeft, ChevronRight, RefreshCw } from 'lucide-react'
import axios from 'axios'
import { MEETING_API_BASE, getCurrentMeetingUser } from '../meetingApi'
import { getOutlookStatus, getOutlookEvents } from '../api'

const pad = (n) => String(n).padStart(2, '0')
const toLocalDate = (date) => `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
const sameDay = (a, b) => toLocalDate(a) === toLocalDate(b)

export default function MeetingCalendarPage() {
  const user = getCurrentMeetingUser()
  const accountKey = user?.email || user?.id?.toString() || 'default'
  const [view, setView] = useState('month')
  const [selectedDate, setSelectedDate] = useState(new Date())
  const [events, setEvents] = useState([])
  const [outlook, setOutlook] = useState({ configured: false, connected: false })
  const [selectedEvent, setSelectedEvent] = useState(null)
  const [error, setError] = useState('')

  const load = async () => {
    setError('')
    const start = new Date(selectedDate.getFullYear(), selectedDate.getMonth() - 1, 1)
    const end = new Date(selectedDate.getFullYear(), selectedDate.getMonth() + 2, 1)
    const combined = []

    if (user?.id) {
      try {
        const [tasksRes, meetingsRes] = await Promise.all([
          axios.get(`${MEETING_API_BASE}/meetings/user/${user.id}/tasks`),
          axios.get(`${MEETING_API_BASE}/meetings/user/${user.id}`),
        ])
        tasksRes.data.forEach((task) => {
          if (!task.deadline_date) return
          const due = new Date(`${task.deadline_date.substring(0, 10)}T12:00:00`)
          combined.push({ id: `task-${task.id}`, title: task.task, start: due, end: due,
            source: 'task', status: task.status || 'Pending', priority: task.priority, owner: task.owner,
            meetingId: task.meeting_id })
        })
        meetingsRes.data.forEach((meeting) => {
          const date = meeting.created_at ? new Date(meeting.created_at) : null
          if (date && !Number.isNaN(date.getTime())) combined.push({ id: `meeting-${meeting.id}`, title: meeting.file_name || 'Meeting',
            start: date, end: date, source: 'internal-meeting', status: 'Scheduled', meetingId: meeting.id })
        })
      } catch (e) { setError('Some internal meeting data could not be loaded.') }
    }

    try {
      const [statusRes, outlookRes] = await Promise.all([
        getOutlookStatus(accountKey),
        getOutlookEvents(start.toISOString(), end.toISOString(), accountKey),
      ])
      setOutlook(statusRes.data)
      if (outlookRes.data.connected) outlookRes.data.events.forEach((event) => combined.push({
        ...event,
        start: event.allDay ? new Date(`${event.start}T00:00:00`) : new Date(event.start),
        end: event.allDay ? new Date(`${event.end || event.start}T00:00:00`) : new Date(event.end),
        source: 'outlook'
      }))
    } catch (e) { /* Outlook is optional */ }
    setEvents(combined)
  }

  useEffect(() => {
    load()
    const intervalId = setInterval(load, 60000)
    return () => clearInterval(intervalId)
  }, [selectedDate, accountKey])

  const navigateDate = (direction) => {
    setSelectedDate((current) => {
      const next = new Date(current)
      if (view === 'month') next.setMonth(next.getMonth() + direction)
      else if (view === 'week') next.setDate(next.getDate() + (7 * direction))
      else next.setDate(next.getDate() + direction)
      return next
    })
  }

  const visibleEvents = useMemo(() => {
    if (view === 'day') return events.filter((event) => sameDay(event.start, selectedDate))
    if (view === 'week') {
      const start = new Date(selectedDate); start.setDate(start.getDate() - start.getDay())
      const end = new Date(start); end.setDate(end.getDate() + 7)
      return events.filter((event) => event.start >= start && event.start < end)
    }
    const year = selectedDate.getFullYear(), month = selectedDate.getMonth()
    return events.filter((event) => event.start.getFullYear() === year && event.start.getMonth() === month)
  }, [events, selectedDate, view])

  const monthDays = useMemo(() => {
    const year = selectedDate.getFullYear(), month = selectedDate.getMonth()
    const first = new Date(year, month, 1)
    const gridStart = new Date(year, month, 1 - first.getDay())
    return Array.from({ length: 42 }, (_, index) => { const date = new Date(gridStart); date.setDate(gridStart.getDate() + index); return date })
  }, [selectedDate])

  const refresh = () => {
    setError('')
    load()
  }

  const refreshOutlook = async () => {
    try {
      const start = new Date(selectedDate.getFullYear(), selectedDate.getMonth() - 1, 1)
      const end = new Date(selectedDate.getFullYear(), selectedDate.getMonth() + 2, 1)
      const { data } = await getOutlookEvents(start.toISOString(), end.toISOString(), accountKey, true)
      setOutlook(data)
      await load()
    } catch (error) {
      setError(error?.response?.data?.detail || 'Outlook refresh failed.')
    }
  }

  const eventClass = (event) => {
    if (event.source === 'outlook') return 'event-outlook'
    if (event.source === 'internal-meeting') return 'event-meeting'
    if (event.status === 'Completed') return 'event-completed'
    if (event.status !== 'Completed' && event.start < new Date()) return 'event-overdue'
    return 'event-task'
  }

  return (
    <div className="meeting-shell unified-calendar">
      <div className="chart-card meeting-panel">
        <div className="meeting-page-header calendar-header">
          <div><p className="eyebrow">Meeting Management</p><h2>Task Calendar</h2></div>
          <div className="calendar-sync-status">
            <span>{outlook.error ? `Outlook sync error: ${outlook.error}` : outlook.connected ? 'Outlook calendar synced' : 'Outlook calendar not configured'}</span>
            {outlook.last_synced && <small>Last synced: {new Date(outlook.last_synced).toLocaleTimeString()}</small>}
            <button className="secondary-btn" onClick={refreshOutlook}><RefreshCw size={16}/>Refresh</button>
          </div>
        </div>

        <div className="calendar-toolbar">
          <div className="calendar-nav"><button className="icon-btn" onClick={() => navigateDate(-1)}><ChevronLeft size={17}/></button><button className="secondary-btn" onClick={() => setSelectedDate(new Date())}>Today</button><button className="icon-btn" onClick={() => navigateDate(1)}><ChevronRight size={17}/></button></div>
          <h3>{view === 'month' ? selectedDate.toLocaleDateString(undefined, { month: 'long', year: 'numeric' }) : selectedDate.toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' })}</h3>
          <div className="calendar-view-buttons">{['day','week','month'].map((name) => <button key={name} className={view === name ? 'active' : ''} onClick={() => setView(name)}>{name[0].toUpperCase()+name.slice(1)}</button>)}</div>
        </div>

        {error && <div className="settings-message">{error}</div>}
        <div className="calendar-legend"><span><i className="legend-outlook"/>Outlook meeting</span><span><i className="legend-meeting"/>Internal meeting</span><span><i className="legend-task"/>Pending task</span><span><i className="legend-completed"/>Completed</span><span><i className="legend-overdue"/>Overdue</span></div>

        {view === 'month' ? (
          <div className="calendar-month-grid"><div className="calendar-weekdays">{['Sun','Mon','Tue','Wed','Thu','Fri','Sat'].map((day) => <strong key={day}>{day}</strong>)}</div>
            <div className="calendar-month-body">{monthDays.map((date) => {
              const dayEvents = visibleEvents.filter((event) => sameDay(event.start, date))
              return <button type="button" key={date.toISOString()} className={`calendar-day ${date.getMonth() !== selectedDate.getMonth() ? 'muted' : ''}`} onClick={() => { setSelectedDate(date); setView('day') }}>
                <span>{date.getDate()}</span>{dayEvents.slice(0,3).map((event) => <i key={event.id} className={eventClass(event)} title={event.title}>{event.title}</i>)}
              </button>
            })}</div>
          </div>
        ) : (
          <div className="calendar-event-list">{visibleEvents.length === 0 ? <div className="empty-state">No meetings or tasks for this period.</div> : visibleEvents.map((event) => (
            <article key={event.id} className={`calendar-event-row ${eventClass(event)}`} onClick={() => setSelectedEvent(event)}>
              <div><strong>{event.title}</strong><span>{event.start.toLocaleString()} {event.source === 'outlook' ? '• Outlook' : event.source === 'internal-meeting' ? '• Internal meeting' : `• ${event.status || 'Task'}`}</span></div>
              {event.owner && <span>Assigned to: {event.owner}</span>}
              {event.priority && <span className="priority-pill">{event.priority}</span>}
            </article>
          ))}</div>
        )}

        {selectedEvent && <div className="calendar-detail-modal" onClick={() => setSelectedEvent(null)}><div onClick={(e) => e.stopPropagation()}><button className="icon-btn" onClick={() => setSelectedEvent(null)}>×</button><p className="eyebrow">Event details</p><h3>{selectedEvent.title}</h3><p><strong>Start:</strong> {selectedEvent.start.toLocaleString()}</p>{selectedEvent.owner && <p><strong>Assigned to:</strong> {selectedEvent.owner}</p>}<p><strong>Status:</strong> {selectedEvent.status || 'Scheduled'}</p>{selectedEvent.location && <p><strong>Location:</strong> {selectedEvent.location}</p>}{selectedEvent.webLink && <a href={selectedEvent.webLink} target="_blank" rel="noreferrer">Open in Outlook</a>}</div></div>}
      </div>
    </div>
  )
}
