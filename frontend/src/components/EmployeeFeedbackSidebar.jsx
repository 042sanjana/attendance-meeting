import React, { useEffect, useMemo, useState } from 'react'
import { CheckCircle2, Clock3, Plus, Trash2, X } from 'lucide-react'
import { createFeedbackTask, deleteFeedbackTask, getFeedbackEmployees, getFeedbackTasks, updateFeedbackTask } from '../api.js'

const currentMonth = () => new Date().toISOString().slice(0, 7)

export default function EmployeeFeedbackSidebar({ open, onClose }) {
  const [month, setMonth] = useState(currentMonth())
  const [employees, setEmployees] = useState([])
  const [tasks, setTasks] = useState([])
  const [showForm, setShowForm] = useState(false)
  const [saving, setSaving] = useState(false)
  const [form, setForm] = useState({ emp_id: '', mentor_name: '', feedback: '', status: 'Pending', due_date: '' })

  const load = async () => {
    try {
      const [{ data: employeeData }, { data: taskData }] = await Promise.all([
        getFeedbackEmployees(),
        getFeedbackTasks(month),
      ])
      setEmployees(employeeData || [])
      setTasks(taskData || [])
    } catch (error) {
      console.error('Failed to load feedback tasks', error)
    }
  }

  useEffect(() => { if (open) load() }, [open, month])

  const pendingCount = useMemo(() => tasks.filter((task) => task.status !== 'Completed').length, [tasks])

  const submit = async (event) => {
    event.preventDefault()
    if (!form.emp_id) return
    setSaving(true)
    try {
      await createFeedbackTask({ ...form, month })
      setForm({ emp_id: '', mentor_name: '', feedback: '', status: 'Pending', due_date: '' })
      setShowForm(false)
      await load()
    } catch (error) {
      alert(error?.response?.data?.detail || 'Could not add feedback task')
    } finally {
      setSaving(false)
    }
  }

  const completeTask = async (task) => {
    await updateFeedbackTask(task.id, { status: 'Completed' })
    await load()
  }

  const removeTask = async (task) => {
    if (!window.confirm(`Remove feedback task for ${task.employee_name}?`)) return
    await deleteFeedbackTask(task.id)
    await load()
  }

  if (!open) return null

  return (
    <>
      <button className="feedback-backdrop" aria-label="Close feedback sidebar" onClick={onClose} />
      <aside className="feedback-sidebar" aria-label="Monthly employee feedback">
        <div className="feedback-header">
          <div>
            <p className="eyebrow">Mentor To-Do</p>
            <h2>Employee Feedback</h2>
          </div>
          <button className="icon-btn" onClick={onClose} aria-label="Close"><X size={18} /></button>
        </div>

        <div className="feedback-toolbar">
          <label>
            <span>Month</span>
            <input type="month" value={month} onChange={(event) => setMonth(event.target.value)} />
          </label>
          <button className="feedback-add-btn" onClick={() => setShowForm((value) => !value)}>
            <Plus size={16} /> Add feedback
          </button>
        </div>

        {showForm && (
          <form className="feedback-form" onSubmit={submit}>
            <label>Employee
              <select value={form.emp_id} onChange={(event) => setForm({ ...form, emp_id: event.target.value })} required>
                <option value="">Select employee</option>
                {employees.map((employee) => (
                  <option key={employee.emp_id} value={employee.emp_id}>{employee.name} · {employee.emp_id}</option>
                ))}
              </select>
            </label>
            <div className="feedback-form-grid">
              <label>Mentor
                <input value={form.mentor_name} onChange={(event) => setForm({ ...form, mentor_name: event.target.value })} placeholder="Mentor name" />
              </label>
              <label>Due date
                <input type="date" value={form.due_date} onChange={(event) => setForm({ ...form, due_date: event.target.value })} />
              </label>
            </div>
            <label>Feedback / task
              <textarea rows="3" value={form.feedback} onChange={(event) => setForm({ ...form, feedback: event.target.value })} placeholder="Monthly feedback, focus area or action item" />
            </label>
            <div className="feedback-form-actions">
              <button type="button" className="secondary-btn" onClick={() => setShowForm(false)}>Cancel</button>
              <button type="submit" className="primary-btn" disabled={saving}>{saving ? 'Saving...' : 'Create reminder'}</button>
            </div>
          </form>
        )}

        <div className="feedback-summary">
          <span>{pendingCount} pending</span>
          <span>{tasks.length - pendingCount} completed</span>
        </div>

        <div className="feedback-list">
          {tasks.length === 0 ? (
            <div className="feedback-empty"><Clock3 size={24} /><strong>No feedback tasks</strong><span>Add one for an employee this month.</span></div>
          ) : tasks.map((task) => (
            <article className={`feedback-task ${task.status === 'Completed' ? 'completed' : ''}`} key={task.id}>
              <div className="feedback-task-top">
                <div>
                  <strong>{task.employee_name}</strong>
                  <span>{task.emp_id}{task.department ? ` · ${task.department}` : ''}</span>
                </div>
                <button className="icon-btn sm" title="Remove" onClick={() => removeTask(task)}><Trash2 size={14} /></button>
              </div>
              {task.feedback && <p>{task.feedback}</p>}
              <div className="feedback-task-meta">
                <span><Clock3 size={13} />{task.due_date ? `Due ${new Date(`${task.due_date}T00:00:00`).toLocaleDateString()}` : 'No due date'}</span>
                {task.status !== 'Completed' ? (
                  <button className="feedback-complete" onClick={() => completeTask(task)}><CheckCircle2 size={14} /> Complete</button>
                ) : <span className="feedback-completed"><CheckCircle2 size={13} /> Completed</span>}
              </div>
            </article>
          ))}
        </div>
      </aside>
    </>
  )
}
