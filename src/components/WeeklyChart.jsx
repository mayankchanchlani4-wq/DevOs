
import { useEffect, useMemo, useState } from 'react'
import './WeeklyChart.css'

const API = 'http://127.0.0.1:5000/api/activity/overview'

const platforms = [
  { key: 'leetcode', label: 'LeetCode' },
  { key: 'codechef', label: 'CodeChef' },
  { key: 'codeforces', label: 'Codeforces' }
]

function getDateKey(date) {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function getMonday(date) {
  const result = new Date(date)
  result.setHours(0, 0, 0, 0)

  const day = result.getDay()
  result.setDate(result.getDate() - (day === 0 ? 6 : day - 1))

  return result
}

function buildWeek(startDate, activityMap) {
  const labels = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

  return labels.map((day, index) => {
    const date = new Date(startDate)
    date.setDate(date.getDate() + index)

    const key = getDateKey(date)

    return {
      day,
      date: key,
      value: activityMap[key] || 0
    }
  })
}

function createActivityMap(records = []) {
  const map = {}

  records.forEach(item => {
    if (!item.date) return

    map[item.date] =
      (map[item.date] || 0) +
      (Number(item.problems_solved) || 0)
  })

  return map
}

function WeeklyChart() {
  const [activityData, setActivityData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()

    async function fetchActivity() {
      try {
        setLoading(true)
        setError('')

        const response = await fetch(API, {
          signal: controller.signal
        })

        if (!response.ok) {
          throw new Error(
            `Unable to fetch activity: ${response.status}`
          )
        }

        const result = await response.json()

        if (result.status !== 'success') {
          throw new Error('Invalid activity response')
        }

        setActivityData(result)
      } catch (err) {
        if (err.name !== 'AbortError') {
          setError(err.message)
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false)
        }
      }
    }

    fetchActivity()

    return () => controller.abort()
  }, [])

  const weeklyData = useMemo(() => {
    if (!activityData) return null

    const today = new Date()
    const thisMonday = getMonday(today)

    const previousMonday = new Date(thisMonday)
    previousMonday.setDate(previousMonday.getDate() - 7)

    const allActivityMap = createActivityMap(
      activityData.daily_activity
    )

    const currentWeek = buildWeek(
      thisMonday,
      allActivityMap
    )

    const previousWeek = buildWeek(
      previousMonday,
      allActivityMap
    )

    const thisWeekTotal = currentWeek.reduce(
      (total, item) => total + item.value,
      0
    )

    const previousWeekTotal = previousWeek.reduce(
      (total, item) => total + item.value,
      0
    )

    const difference = thisWeekTotal - previousWeekTotal

    const percentage = previousWeekTotal > 0
      ? Math.round(
          (difference / previousWeekTotal) * 100
        )
      : null

    const activeDays = currentWeek.filter(
      item => item.value > 0
    ).length

    const bestDay = currentWeek.reduce(
      (best, item) =>
        item.value > best.value ? item : best,
      { day: '-', date: null, value: 0 }
    )

    const maxValue = Math.max(
      1,
      ...currentWeek.map(item => item.value)
    )

    // Platform-wise current week activity.
    const platformStats = platforms.map(platform => {
      const platformMap = createActivityMap(
        activityData.platform_daily_activity?.[platform.key]
      )

      const total = currentWeek.reduce(
        (sum, item) => sum + (platformMap[item.date] || 0),
        0
      )

      return {
        ...platform,
        total
      }
    })

    return {
      currentWeek,
      previousWeek,
      thisWeekTotal,
      previousWeekTotal,
      difference,
      percentage,
      activeDays,
      bestDay,
      maxValue,
      platformStats
    }
  }, [activityData])

  if (loading) {
    return (
      <div className="weekly-card">
        <h2>Weekly Progress</h2>
        <p>Loading verified coding activity...</p>
      </div>
    )
  }

  if (error) {
    return (
      <div className="weekly-card">
        <h2>Weekly Progress</h2>
        <p className="weekly-error">
          {error}. Make sure the backend is running.
        </p>
      </div>
    )
  }

  if (!weeklyData) return null

  const percentageLabel =
    weeklyData.percentage === null
      ? weeklyData.thisWeekTotal > 0
        ? `+${weeklyData.difference}`
        : 'N/A'
      : `${weeklyData.percentage > 0 ? '+' : ''}${weeklyData.percentage}%`

  return (
    <div className="weekly-card">
      <div className="weekly-heading">
        <div>
          <h2>Weekly Progress</h2>
          <p>Verified coding performance and consistency</p>
        </div>

        <span className="weekly-live">LIVE DATA</span>
      </div>

      <div className="weekly-summary">
        <div>
          <strong>{weeklyData.thisWeekTotal}</strong>
          <span>Problems this week</span>
        </div>

        <div>
          <strong>{weeklyData.previousWeekTotal}</strong>
          <span>Previous week</span>
        </div>

        <div>
          <strong>{percentageLabel}</strong>
          <span>Week-on-week change</span>
        </div>
      </div>

      <div className="bar-chart">
        {weeklyData.currentWeek.map(item => {
          const height = item.value === 0
            ? 3
            : Math.max(
                8,
                (item.value / weeklyData.maxValue) * 130
              )

          return (
            <div className="bar-item" key={item.date}>
              <span>{item.value}</span>

              <div className="bar-track">
                <div
                  className="bar-fill"
                  style={{ height: `${height}px` }}
                  title={`${item.value} problems on ${item.date}`}
                />
              </div>

              <small>{item.day}</small>
            </div>
          )
        })}
      </div>

      <div className="weekly-extra-stats">
        <div>
          <strong>{weeklyData.activeDays}/7</strong>
          <span>Active days</span>
        </div>

        <div>
          <strong>
            {weeklyData.bestDay.value > 0
              ? weeklyData.bestDay.value
              : 0}
          </strong>
          <span>
            Best day
            {weeklyData.bestDay.date
              ? ` · ${weeklyData.bestDay.day}`
              : ''}
          </span>
        </div>
      </div>

      <div className="weekly-platforms">
        <h3>Platform Breakdown</h3>

        {weeklyData.platformStats.map(platform => (
          <div className="weekly-platform-row" key={platform.key}>
            <span>{platform.label}</span>
            <strong>{platform.total}</strong>
          </div>
        ))}
      </div>

      {weeklyData.thisWeekTotal === 0 && (
        <p className="weekly-empty">
          No verified problems recorded this week yet.
        </p>
      )}
    </div>
  )
}

export default WeeklyChart
