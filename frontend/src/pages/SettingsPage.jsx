import { useEffect, useMemo, useState } from 'react'
import { Camera, Edit3, RefreshCw, Save, X } from 'lucide-react'
import { getProfile, updateProfile, getOutlookStatus, getOutlookEvents } from '../api'
import { getCurrentMeetingUser } from '../meetingApi'

function calculateAge(dob) {
  if (!dob) return 'Not provided'
  const birth = new Date(`${dob}T00:00:00`)
  if (Number.isNaN(birth.getTime())) return 'Not provided'
  const today = new Date()
  let age = today.getFullYear() - birth.getFullYear()
  if (today < new Date(today.getFullYear(), birth.getMonth(), birth.getDate())) age--
  return age
}

export default function SettingsPage() {
  const meetingUser = getCurrentMeetingUser()
  const accountKey = meetingUser?.email || meetingUser?.id?.toString() || 'default'
  const [profile, setProfile] = useState(null)
  const [draft, setDraft] = useState(null)
  const [editing, setEditing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState('')
  const [outlook, setOutlook] = useState({ configured: false, connected: false })

  const load = async () => {
    try {
      const [{ data }, outlookRes] = await Promise.all([getProfile(accountKey), getOutlookStatus(accountKey)])
      setProfile(data)
      setDraft({ ...data, notification_preferences: data.notification_preferences || { taskReminders: true, meetingReminders: true, desktopNotifications: false } })
      setOutlook(outlookRes.data)
    } catch (error) { setMessage(error?.response?.data?.detail || 'Failed to load settings.') }
  }

  useEffect(() => { load() }, [accountKey])

  const personal = useMemo(() => profile ? [
    ['Full name', profile.full_name || 'Not provided'], ['Employee ID', profile.employee_id || 'Not provided'],
    ['Email address', profile.email || 'Not provided'], ['Phone number', profile.phone || 'Not provided'],
    ['Date of birth', profile.dob || 'Not provided'], ['Age', profile.dob ? calculateAge(profile.dob) : 'Not provided'],
    ['Gender', profile.gender || 'Not provided'],
  ] : [], [profile])

  const professional = useMemo(() => profile ? [
    ['Department', profile.department || 'Not provided'], ['Designation', profile.designation || 'Not provided'],
    ['Reporting manager', profile.reporting_manager || 'Not provided'], ['Location', profile.location || 'Not provided'],
    ['Joining date', profile.joining_date || 'Not provided'],
  ] : [], [profile])

  const setField = (field, value) => setDraft((current) => ({ ...current, [field]: value }))

  const save = async () => {
    setSaving(true)
    setMessage('')
    try {
      const { data } = await updateProfile(accountKey, draft)
      setProfile(data)
      setDraft({ ...data, notification_preferences: data.notification_preferences || {} })
      setEditing(false)
      setMessage('Profile updated successfully.')
    } catch (error) { setMessage(error?.response?.data?.detail || 'Unable to save profile.') }
    finally { setSaving(false) }
  }

  useEffect(() => {
    load()
    const intervalId = setInterval(load, 60000)
    return () => clearInterval(intervalId)
  }, [accountKey])

  const refreshOutlook = async () => {
    setMessage('Refreshing Outlook calendar...')
    try {
      const { data } = await getOutlookEvents(undefined, undefined, accountKey, true)
      setOutlook(data)
      setMessage(data.error || 'Outlook calendar refreshed.')
    } catch (error) {
      setMessage(error?.response?.data?.detail || 'Failed to refresh Outlook calendar.')
    }
  }

  const renderField = (label, field, type = 'text') => (
    <label className="settings-field"><span>{label}</span><input type={type} value={draft?.[field] || ''} onChange={(e) => setField(field, e.target.value)} /></label>
  )

  return (
    <div className="settings-page">
      <div className="settings-header"><div><p className="eyebrow">Account</p><h2>Settings</h2></div>
        {!editing ? <button className="primary-btn" onClick={() => setEditing(true)}><Edit3 size={16}/>Edit Profile</button> : <div className="settings-actions"><button className="secondary-btn" onClick={() => { setDraft(profile); setEditing(false) }}><X size={16}/>Cancel</button><button className="primary-btn" disabled={saving} onClick={save}><Save size={16}/>{saving ? 'Saving…' : 'Save Changes'}</button></div>}
      </div>
      {message && <div className="settings-message">{message}</div>}

      <section className="settings-card profile-overview">
        <div className="settings-section-title"><h3>My Profile</h3><span>Personal and professional information</span></div>
        <div className="profile-photo-row">
          <div className="profile-photo">{profile?.photo_url ? <img src={profile.photo_url} alt="Profile"/> : <span>{(profile?.full_name || meetingUser?.name || 'User').charAt(0).toUpperCase()}</span>}</div>
          {editing && <label className="settings-photo-label"><Camera size={15}/>Photo URL<input value={draft?.photo_url || ''} onChange={(e) => setField('photo_url', e.target.value)} /></label>}
        </div>
      </section>

      <div className="settings-grid">
        <section className="settings-card">
          <div className="settings-section-title"><h3>Personal Information</h3></div>
          {editing ? <div className="settings-form-grid">
            {renderField('Full name', 'full_name')}{renderField('Employee ID', 'employee_id')}{renderField('Email address', 'email', 'email')}{renderField('Phone number', 'phone', 'tel')}
            {renderField('Date of birth', 'dob', 'date')}{renderField('Gender', 'gender')}
          </div> : <div className="settings-info-grid">{personal.map(([label, value]) => <div key={label}><span>{label}</span><strong>{value}</strong></div>)}</div>}
        </section>

        <section className="settings-card">
          <div className="settings-section-title"><h3>Professional Information</h3></div>
          {editing ? <div className="settings-form-grid">
            {renderField('Department', 'department')}{renderField('Designation', 'designation')}{renderField('Reporting manager', 'reporting_manager')}{renderField('Location', 'location')}{renderField('Joining date', 'joining_date', 'date')}
          </div> : <div className="settings-info-grid">{professional.map(([label, value]) => <div key={label}><span>{label}</span><strong>{value}</strong></div>)}</div>}
        </section>

        <section className="settings-card">
          <div className="settings-section-title"><h3>Notification Preferences</h3></div>
          {['taskReminders', 'meetingReminders', 'desktopNotifications'].map((key) => (
            <label className="settings-toggle" key={key}><span>{key === 'taskReminders' ? 'Task and deadline reminders' : key === 'meetingReminders' ? 'Meeting reminders' : 'Browser desktop notifications'}</span>
              <input type="checkbox" checked={draft?.notification_preferences?.[key] ?? false} onChange={(e) => setDraft((current) => ({ ...current, notification_preferences: { ...(current.notification_preferences || {}), [key]: e.target.checked } }))}/>
            </label>
          ))}
        </section>

        <section className="settings-card">
          <div className="settings-section-title"><h3>Account Settings</h3></div>
          <div className="outlook-account">
            <div>
              <strong>Microsoft Outlook</strong>
              <span>{outlook.error ? `Sync error: ${outlook.error}` : outlook.connected ? 'Calendar connected by published ICS link' : 'Published ICS link not configured'}</span>
              {outlook.last_synced && <small>Last synced: {new Date(outlook.last_synced).toLocaleString()}</small>}
            </div>
            <button className="secondary-btn" onClick={refreshOutlook}><RefreshCw size={16}/>Refresh</button>
          </div>
        </section>
      </div>
    </div>
  )
}
