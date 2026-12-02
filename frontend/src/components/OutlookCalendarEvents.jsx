
import { useEffect, useState } from 'react'

import {
  getOutlookEvents,
  syncOutlookEvents
} from '../api'

import {
  CalendarDays,
  RefreshCw,
  MapPin,
  Clock
} from 'lucide-react'

export default function OutlookCalendarEvents() {

  const [events, setEvents] = useState([])
  const [loading, setLoading] = useState(true)
  const [syncing, setSyncing] = useState(false)
  const [error, setError] = useState('')

  // Fetch Outlook events from FastAPI
  const loadEvents = async () => {
    try {
      const response = await getOutlookEvents()

      setEvents(
        Array.isArray(response.data)
          ? response.data
          : []
      )

      setError('')
    } catch (err) {
      console.error('Outlook events error:', err)
      setError('Unable to load Outlook meetings')
    } finally {
      setLoading(false)
    }
  }

  // Manually synchronize Outlook events
  const manualSync = async () => {
    try {
      setSyncing(true)
      setError('')

      await syncOutlookEvents()

      await loadEvents()

    } catch (err) {
      console.error('Outlook sync error:', err)
      setError('Outlook synchronization failed')
    } finally {
      setSyncing(false)
    }
  }

  // Load events when component opens
  // Refresh displayed events every 30 seconds
  useEffect(() => {

    loadEvents()

    const interval = setInterval(() => {
      loadEvents()
    }, 30000)

    return () => clearInterval(interval)

  }, [])

  // Format date and time
  const formatDate = (value) => {

    if (!value) return 'Not available'

    const date = new Date(value)

    if (Number.isNaN(date.getTime())) {
      return 'Invalid date'
    }

    return date.toLocaleString(undefined, {
      dateStyle: 'medium',
      timeStyle: 'short'
    })
  }

  if (loading) {
    return <p>Loading Outlook meetings...</p>
  }

  return (

    <div className="outlook-calendar">

      <div className="outlook-header">

        <div>

          <h2>
            <CalendarDays size={20} />
            Outlook Meetings
          </h2>

          <p>
            Imported from your Outlook calendar
          </p>

        </div>

        <button
          onClick={manualSync}
          disabled={syncing}
        >

          <RefreshCw size={16} />

          {syncing ? 'Syncing...' : 'Sync now'}

        </button>

      </div>

      {error && (
        <p className="error-message">
          {error}
        </p>
      )}

      {events.length === 0 ? (

        <p>No Outlook meetings found.</p>

      ) : (

        events.map(event => (

          <div
            key={event.id}
            className="outlook-event"
          >

            <h3>
              {event.title || 'Untitled meeting'}
            </h3>

            <p>
              <Clock size={15} />
              {formatDate(event.start)}
            </p>

            <p>
              <Clock size={15} />
              {formatDate(event.end)}
            </p>

            {event.location && (

              <p>
                <MapPin size={15} />
                {event.location}
              </p>

            )}

            <span className="outlook-source">
              Outlook
            </span>

          </div>

        ))

      )}

    </div>

  )
}
