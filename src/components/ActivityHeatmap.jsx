
import { useEffect, useMemo, useState, useCallback } from 'react'
import './ActivityHeatmap.css'

const API_URL = 'http://127.0.0.1:5000/api/activity/overview'

const filters = [
  { label: 'All Platforms', value: 'all' },
  { label: 'LeetCode', value: 'leetcode' },
  { label: 'CodeChef', value: 'codechef' },
  { label: 'Codeforces', value: 'codeforces' }
]

function getDateKey(date) {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')

  return `${year}-${month}-${day}`
}

function getActivityLevel(count) {
  if (count === 0) return 0
  if (count === 1) return 1
  if (count <= 3) return 2
  if (count <= 5) return 3
  return 4
}

function ActivityHeatmap() {
  const [selectedPlatform, setSelectedPlatform] = useState('all')
  const [activityData, setActivityData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [lastUpdated, setLastUpdated] = useState(null)

  const fetchActivity = useCallback(async (manual = false) => {
    try {
      if (manual) {
        setRefreshing(true)
      } else {
        setLoading(true)
      }

      setError('')

      const response = await fetch(
        `${API_URL}?_=${Date.now()}`,
        { cache: 'no-store' }
      )

      if (!response.ok) {
        throw new Error(`Activity API error: ${response.status}`)
      }

      const data = await response.json()

      if (data.status !== 'success') {
        throw new Error('Invalid activity API response')
      }

      setActivityData(data)
      setLastUpdated(new Date())
    } catch (err) {
      setError(err.message || 'Could not load activity')
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [])

  // Initial fetch and automatic refresh every 30 seconds.
  useEffect(() => {
    fetchActivity()

    const interval = setInterval(() => {
      fetchActivity(true)
    }, 30000)

    return () => clearInterval(interval)
  }, [fetchActivity])

  const dailyActivity = useMemo(() => {
    if (!activityData) return []

    if (selectedPlatform === 'all') {
      return activityData.daily_activity || []
    }

    return activityData.platform_daily_activity?.[selectedPlatform] || []
  }, [activityData, selectedPlatform])

  const activityMap = useMemo(() => {
    const map = {}

    dailyActivity.forEach((item) => {
      map[item.date] = Number(item.problems_solved) || 0
    })

    return map
  }, [dailyActivity])

  const calendarDays = useMemo(() => {
    const days = []
    const today = new Date()

    for (let i = 364; i >= 0; i--) {
      const date = new Date(
        today.getFullYear(),
        today.getMonth(),
        today.getDate()
      )

      date.setDate(date.getDate() - i)

      const dateKey = getDateKey(date)
      const count = activityMap[dateKey] || 0

      days.push({
        date: dateKey,
        count,
        level: getActivityLevel(count)
      })
    }

    return days
  }, [activityMap])

  const stats = useMemo(() => {
    const totalProblems = dailyActivity.reduce(
      (total, day) => total + (Number(day.problems_solved) || 0),
      0
    )

    const activeDays = dailyActivity.filter(
      (day) => Number(day.problems_solved) > 0
    ).length

    const bestDay = dailyActivity.reduce(
      (best, day) => {
        const count = Number(day.problems_solved) || 0

        return count > best.count
          ? { date: day.date, count }
          : best
      },
      { date: null, count: 0 }
    )

    return {
      totalProblems,
      activeDays,
      bestDay
    }
  }, [dailyActivity])

  const platformName =
    filters.find((item) => item.value === selectedPlatform)?.label ||
    'All Platforms'

  return (
    <div className="heatmap-card">
      <div className="section-heading">
        <div>
          <h2>Coding Activity</h2>
          <p>Your coding consistency over the last 12 months</p>
        </div>

        <div className="heatmap-actions">
          <button
            className="heatmap-refresh"
            onClick={() => fetchActivity(true)}
            disabled={refreshing}
            title="Refresh coding activity"
          >
            {refreshing ? 'Refreshing...' : '↻ Refresh'}
          </button>

          <span className={`live-label ${error ? 'offline' : ''}`}>
            {loading ? 'LOADING' : error ? 'OFFLINE' : 'LIVE DATA'}
          </span>
        </div>
      </div>

      {lastUpdated && (
        <p className="heatmap-updated">
          Last updated: {lastUpdated.toLocaleTimeString()}
        </p>
      )}

      <div className="heatmap-filters">
        {filters.map((filter) => (
          <button
            key={filter.value}
            className={`heatmap-filter ${
              selectedPlatform === filter.value ? 'active' : ''
            }`}
            onClick={() => setSelectedPlatform(filter.value)}
          >
            {filter.label}
          </button>
        ))}
      </div>

      {error ? (
        <p className="heatmap-message">
          {error}. Make sure the DevOS backend is running.
        </p>
      ) : loading ? (
        <p className="heatmap-message">
          Loading coding activity...
        </p>
      ) : (
        <>
          <div className="heatmap-summary">
            <strong>{stats.totalProblems}</strong>
            <span>recorded problems on {platformName}</span>
          </div>

          <div className="heatmap-summary">
            <span>
              {stats.activeDays} active days
              {' · '}
              Best day: {stats.bestDay.count}
              {stats.bestDay.date ? ` (${stats.bestDay.date})` : ''}
            </span>
          </div>

          <div className="heatmap-scroll">
            <div className="heatmap">
              {calendarDays.map((day) => (
                <div
                  key={day.date}
                  className={`heat-cell level-${day.level}`}
                  title={`${day.count} problems on ${day.date}`}
                />
              ))}
            </div>
          </div>

          {stats.totalProblems === 0 && (
            <p className="heatmap-message">
              No activity has been imported for {platformName} yet.
            </p>
          )}

          <div className="heatmap-legend">
            <span>Less</span>

            {[0, 1, 2, 3, 4].map((level) => (
              <div
                key={level}
                className={`heat-cell level-${level}`}
              />
            ))}

            <span>More</span>
          </div>
        </>
      )}
    </div>
  )
}

export default ActivityHeatmap
