
import { useCallback, useEffect, useRef, useState } from 'react'
import './DsaTracker.css'

const API = 'http://127.0.0.1:5000/api/dsa'
const REFRESH_INTERVAL = 30000

const initialForm = {
  problem_name: '',
  platform: 'LeetCode',
  difficulty: 'Medium',
  topic: 'Arrays',
  problem_url: '',
  notes: ''
}

const DSA_TOPICS = [
  'Arrays',
  'Strings',
  'Hashing',
  'Two Pointers',
  'Sliding Window',
  'Binary Search',
  'Sorting',
  'Linked Lists',
  'Stacks',
  'Queues',
  'Recursion',
  'Backtracking',
  'Trees',
  'Binary Search Trees',
  'Heaps',
  'Graphs',
  'Greedy',
  'Dynamic Programming',
  'Tries',
  'Bit Manipulation',
  'Math',
  'Unclassified'
]

function getProblemKey(problem) {
  return problem.external_id
    ? `${problem.platform}-${problem.external_id}`
    : `${problem.platform}-${problem.id}`
}

function DsaTracker() {
  const [data, setData] = useState(null)
  const [form, setForm] = useState(initialForm)

  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)

  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const [connectionStatus, setConnectionStatus] = useState('Connecting')
  const [lastUpdated, setLastUpdated] = useState(null)

  const [newProblems, setNewProblems] = useState([])
  const [notificationEnabled, setNotificationEnabled] = useState(
    typeof window !== 'undefined' &&
    'Notification' in window &&
    Notification.permission === 'granted'
  )

  const seenProblems = useRef(new Set())
  const firstLoad = useRef(true)
  const requestInProgress = useRef(false)

  // =========================================
  // LOAD DSA DATA
  // =========================================

  const loadData = useCallback(async (notify = true) => {
    if (requestInProgress.current) return

    requestInProgress.current = true

    try {
      const response = await fetch(`${API}/overview`)
      const result = await response.json()

      if (!response.ok || result.status === 'error') {
        throw new Error(result.message || 'Could not load DSA data')
      }

      const problems = result.recent_problems || []

      const currentKeys = new Set(
        problems.map(getProblemKey)
      )

      // First load establishes the baseline.
      if (firstLoad.current) {
        seenProblems.current = currentKeys
        firstLoad.current = false
      } else {
        const detected = problems.filter(problem => {
          return !seenProblems.current.has(getProblemKey(problem))
        })

        if (detected.length > 0 && notify) {
          setNewProblems(previous => {
            const combined = [...detected, ...previous]

            const unique = new Map(
              combined.map(problem => [
                getProblemKey(problem),
                problem
              ])
            )

            return [...unique.values()].slice(0, 10)
          })

          if (
            notificationEnabled &&
            'Notification' in window &&
            Notification.permission === 'granted'
          ) {
            detected.forEach(problem => {
              new Notification('JARVIS: New DSA Problem', {
                body: `${problem.problem_name} accepted on ${problem.platform}`,
                icon: '/favicon.ico'
              })
            })
          }
        }

        currentKeys.forEach(key => {
          seenProblems.current.add(key)
        })
      }

      setData(result)
      setConnectionStatus('Live')
      setLastUpdated(new Date())
      setError('')

    } catch (err) {
      setConnectionStatus('Offline')
      setError(err.message)

    } finally {
      setLoading(false)
      requestInProgress.current = false
    }
  }, [notificationEnabled])

  // =========================================
  // AUTOMATIC REFRESH EVERY 30 SECONDS
  // =========================================

  useEffect(() => {
    loadData(false)

    const interval = setInterval(() => {
      loadData(true)
    }, REFRESH_INTERVAL)

    return () => clearInterval(interval)
  }, [loadData])

  // =========================================
  // ENABLE BROWSER NOTIFICATIONS
  // =========================================

  async function enableNotifications() {
    if (!('Notification' in window)) {
      setError('Browser notifications are not supported.')
      return
    }

    const permission = await Notification.requestPermission()

    if (permission === 'granted') {
      setNotificationEnabled(true)
      setSuccess('Browser notifications enabled.')
    } else {
      setNotificationEnabled(false)
      setError('Browser notification permission was not granted.')
    }
  }

  // =========================================
  // FORM HANDLING
  // =========================================

  function updateForm(e) {
    setForm(previous => ({
      ...previous,
      [e.target.name]: e.target.value
    }))
  }

  async function addProblem(e) {
    e.preventDefault()

    if (!form.problem_name.trim()) return

    setSaving(true)
    setError('')
    setSuccess('')

    try {
      const response = await fetch(`${API}/problems`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify(form)
      })

      const result = await response.json()

      if (!response.ok || result.status === 'error') {
        throw new Error(result.message || 'Could not save problem')
      }

      setSuccess('Problem added successfully.')
      setForm(initialForm)

      // Refresh without triggering a new-problem notification.
      await loadData(false)

    } catch (err) {
      setError(err.message)

    } finally {
      setSaving(false)
    }
  }

  // =========================================
  // DATA
  // =========================================

  const summary = data?.summary || {}
  const topics = data?.topics || []
  const problems = data?.recent_problems || []

  const totalProblems =
    summary.total_problems ??
    summary.total_solved ??
    0

  const todayProblems =
    summary.solved_today ??
    summary.today_solved ??
    0

  const weeklyProblems =
    summary.solved_last_7_days ??
    summary.last_7_days ??
    0

  const activeDays = summary.active_days ?? 0

  if (loading) {
    return (
      <div className="dsa-loading">
        Loading DSA Command Center...
      </div>
    )
  }

  // =========================================
  // UI
  // =========================================

  return (
    <section className="dsa-page">

      {/* HEADER */}

      <div className="dsa-heading">
        <div>
          <span className="dsa-eyebrow">
            DEVELOPER INTELLIGENCE
          </span>

          <h1>DSA Tracker</h1>

          <p>
            Track your problem-solving journey and master every topic.
          </p>
        </div>

        <div className="dsa-header-actions">

          <div className={`dsa-live-status ${
            connectionStatus === 'Live' ? 'online' : 'offline'
          }`}>
            <span className="dsa-live-dot" />
            {connectionStatus}
          </div>

          <button
            className="dsa-refresh"
            onClick={() => loadData(true)}
          >
            ↻ Refresh
          </button>

        </div>
      </div>

      {/* LAST UPDATED */}

      <div className="dsa-update-info">
        <span>
          Last updated:{' '}
          {lastUpdated
            ? lastUpdated.toLocaleTimeString()
            : 'Waiting for data'}
        </span>

        <span>Auto-refresh: 30 seconds</span>
      </div>

      {/* MESSAGES */}

      {error && (
        <div className="dsa-message error">
          {error}
        </div>
      )}

      {success && (
        <div className="dsa-message success">
          {success}
        </div>
      )}

      {/* NEW PROBLEM NOTIFICATIONS */}

      {newProblems.length > 0 && (
        <div className="dsa-new-problems">

          <div className="dsa-new-heading">
            <div>
              <strong>New problems detected!</strong>
              <p>JARVIS found newly recorded DSA problems.</p>
            </div>

            <button
              onClick={() => setNewProblems([])}
              className="dsa-dismiss"
            >
              Dismiss
            </button>
          </div>

          {newProblems.map(problem => (
            <div
              className="dsa-new-problem"
              key={getProblemKey(problem)}
            >
              <span>⚡</span>

              <div>
                <strong>{problem.problem_name}</strong>
                <small>
                  {problem.platform} · {problem.topic || 'Unclassified'}
                </small>
              </div>
            </div>
          ))}

        </div>
      )}

      {/* SUMMARY CARDS */}

      <div className="dsa-stats">

        <div className="dsa-stat-card">
          <span>Total Problems</span>
          <strong>{totalProblems}</strong>
          <small>Problems recorded</small>
        </div>

        <div className="dsa-stat-card">
          <span>Today's Progress</span>
          <strong>{todayProblems}</strong>
          <small>Problems solved today</small>
        </div>

        <div className="dsa-stat-card">
          <span>Last 7 Days</span>
          <strong>{weeklyProblems}</strong>
          <small>Weekly problem count</small>
        </div>

        <div className="dsa-stat-card">
          <span>Active Days</span>
          <strong>{activeDays}</strong>
          <small>Days with recorded activity</small>
        </div>

      </div>

      {/* NOTIFICATION SETTINGS */}

      <div className="dsa-section dsa-notification-settings">
        <div>
          <h2>JARVIS Notifications</h2>
          <p>
            Get browser alerts when new problems are detected.
          </p>
        </div>

        <button
          className="dsa-submit"
          type="button"
          onClick={enableNotifications}
          disabled={notificationEnabled}
        >
          {notificationEnabled
            ? '✓ Notifications Enabled'
            : 'Enable Notifications'}
        </button>
      </div>

      {/* ADD PROBLEM */}

      <div className="dsa-section">
        <div className="dsa-section-heading">
          <div>
            <h2>Log a Solved Problem</h2>
            <p>Record your latest DSA practice.</p>
          </div>

          <span className="dsa-section-icon">＋</span>
        </div>

        <form className="dsa-form" onSubmit={addProblem}>

          <div className="dsa-form-grid">

            <label>
              Problem Name
              <input
                name="problem_name"
                value={form.problem_name}
                onChange={updateForm}
                placeholder="e.g. Two Sum"
                required
              />
            </label>

            <label>
              Platform
              <select
                name="platform"
                value={form.platform}
                onChange={updateForm}
              >
                <option>LeetCode</option>
                <option>CodeChef</option>
                <option>Codeforces</option>
                <option>GFG</option>
                <option>Other</option>
              </select>
            </label>

            <label>
              Difficulty
              <select
                name="difficulty"
                value={form.difficulty}
                onChange={updateForm}
              >
                <option>Easy</option>
                <option>Medium</option>
                <option>Hard</option>
              </select>
            </label>

            <label>
              DSA Topic
              <select
                name="topic"
                value={form.topic}
                onChange={updateForm}
              >
                {DSA_TOPICS.map(topic => (
                  <option key={topic}>{topic}</option>
                ))}
              </select>
            </label>

            <label className="dsa-full-width">
              Problem URL (optional)
              <input
                name="problem_url"
                value={form.problem_url}
                onChange={updateForm}
                placeholder="https://..."
              />
            </label>

            <label className="dsa-full-width">
              Notes (optional)
              <textarea
                name="notes"
                value={form.notes}
                onChange={updateForm}
                placeholder="What did you learn from this problem?"
                rows="3"
              />
            </label>

          </div>

          <button
            className="dsa-submit"
            type="submit"
            disabled={saving}
          >
            {saving ? 'Saving...' : '+ Add Problem'}
          </button>

        </form>
      </div>

      {/* TOPIC PROGRESS */}

      <div className="dsa-section">

        <div className="dsa-section-heading">
          <div>
            <h2>Topic Mastery</h2>
            <p>Your progress across the DSA roadmap.</p>
          </div>
        </div>

        <div className="dsa-topic-grid">

          {topics.map((topic, index) => {
            const name = typeof topic === 'string'
              ? topic
              : topic.topic || topic.name || 'Topic'

            const solved = Number(
              topic.solved ??
              topic.solved_count ??
              topic.problems_solved ??
              topic.count ??
              0
            )

            const target = Number(
              topic.target ||
              topic.target_problems ||
              20
            )

            const progress = target > 0
              ? Math.min((solved / target) * 100, 100)
              : 0

            return (
              <div
                className="dsa-topic-card"
                key={name + index}
              >
                <div className="dsa-topic-top">
                  <strong>{name}</strong>
                  <span>{solved}/{target}</span>
                </div>

                <div className="dsa-progress-track">
                  <div
                    className="dsa-progress-fill"
                    style={{ width: `${progress}%` }}
                  />
                </div>

                <small>
                  {Math.round(progress)}% completed
                </small>
              </div>
            )
          })}

        </div>
      </div>

      {/* RECENT PROBLEMS */}

      <div className="dsa-section">

        <div className="dsa-section-heading">
          <div>
            <h2>Recently Solved</h2>
            <p>Your latest recorded problems.</p>
          </div>
        </div>

        {problems.length === 0 ? (
          <div className="dsa-empty">
            No problems recorded yet. Add your first solved problem above.
          </div>
        ) : (
          <div className="dsa-table-wrapper">

            <table className="dsa-table">

              <thead>
                <tr>
                  <th>Problem</th>
                  <th>Platform</th>
                  <th>Topic</th>
                  <th>Difficulty</th>
                  <th>Date</th>
                </tr>
              </thead>

              <tbody>
                {problems.map((problem, index) => (
                  <tr key={getProblemKey(problem) || index}>

                    <td>
                      {problem.problem_url ? (
                        <a
                          href={problem.problem_url}
                          target="_blank"
                          rel="noreferrer"
                        >
                          {problem.problem_name}
                        </a>
                      ) : (
                        problem.problem_name
                      )}
                    </td>

                    <td>{problem.platform}</td>

                    <td>{problem.topic || '—'}</td>

                    <td>{problem.difficulty || '—'}</td>

                    <td>
                      {problem.solved_at
                        ? new Date(problem.solved_at).toLocaleDateString()
                        : problem.created_at
                          ? new Date(problem.created_at).toLocaleDateString()
                          : '—'}
                    </td>

                  </tr>
                ))}
              </tbody>

            </table>

          </div>
        )}

      </div>

    </section>
  )
}

export default DsaTracker
