
import { useEffect, useState } from 'react'

import Sidebar from './components/sidebar.jsx'
import Topbar from './components/topbar.jsx'
import StatCard from './components/StatCard.jsx'
import ActivityHeatmap from './components/ActivityHeatmap.jsx'
import WeeklyChart from './components/WeeklyChart.jsx'
import GitHubStats from './components/GitHubStats.jsx'
import GitHubRepos from './components/GitHubRepos.jsx'
import Jarvis from './components/Jarvis.jsx'
import DsaTracker from './components/DsaTracker.jsx'

import './App.css'

const API = 'http://127.0.0.1:5000'

const EMPTY_PLATFORMS = {
  leetcode: null,
  codechef: null,
  codeforces: null
}

// =========================================
// HELPER FUNCTIONS
// =========================================

function getSolvedCount(profile) {
  if (!profile || profile.status !== 'success') return null

  const count = profile.total_solved

  return count !== null &&
    count !== undefined &&
    Number.isFinite(Number(count))
    ? Number(count)
    : null
}

function getPlatformSubtitle(profile, platform) {
  if (!profile) return 'Loading statistics...'

  if (profile.status !== 'success') {
    return 'Data temporarily unavailable'
  }

  if (platform === 'leetcode') {
    return profile.contest_rating != null
      ? `Contest Rating: ${Math.round(profile.contest_rating)}`
      : 'Profile statistics'
  }

  if (platform === 'codechef') {
    return profile.stars
      ? `${profile.stars} Star | Rating: ${profile.rating ?? '--'}`
      : `Rating: ${profile.rating ?? '--'}`
  }

  if (platform === 'codeforces') {
    return `${profile.rank || 'Unrated'} | Rating: ${profile.rating ?? '--'}`
  }

  return 'Live statistics'
}

// =========================================
// MAIN APP
// =========================================

function App() {
  const [githubData, setGithubData] = useState(null)
  const [githubLoading, setGithubLoading] = useState(true)
  const [githubError, setGithubError] = useState('')

  const [platforms, setPlatforms] = useState(EMPTY_PLATFORMS)
  const [platformLoading, setPlatformLoading] = useState(true)
  const [platformError, setPlatformError] = useState('')
  const [platformFetchedAt, setPlatformFetchedAt] = useState(null)

  const [activePage, setActivePage] = useState('Overview')

  const [token, setToken] = useState(
    sessionStorage.getItem('devos_admin_token')
  )

  const [authChecking, setAuthChecking] = useState(true)

  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)

  const [loginLoading, setLoginLoading] = useState(false)
  const [loginError, setLoginError] = useState('')

  // =========================================
  // VERIFY EXISTING ADMIN SESSION
  // =========================================

  useEffect(() => {
    async function verifyAdmin() {
      if (!token) {
        setAuthChecking(false)
        return
      }

      try {
        const response = await fetch(`${API}/api/auth/verify`, {
          headers: {
            Authorization: `Bearer ${token}`
          }
        })

        if (!response.ok) {
          throw new Error('Session expired')
        }
      } catch {
        sessionStorage.removeItem('devos_admin_token')
        setToken(null)
      } finally {
        setAuthChecking(false)
      }
    }

    verifyAdmin()
  }, [])

  // =========================================
  // ADMIN LOGIN
  // =========================================

  async function handleLogin(e) {
    e.preventDefault()

    setLoginLoading(true)
    setLoginError('')

    try {
      const response = await fetch(`${API}/api/auth/login`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({ password })
      })

      const result = await response.json()

      if (!response.ok || !result.token) {
        throw new Error(
          result.message || 'Invalid administrator credentials'
        )
      }

      sessionStorage.setItem('devos_admin_token', result.token)

      setToken(result.token)
      setPassword('')
      setShowPassword(false)
      setLoginError('')
      setActivePage('Overview')
    } catch (error) {
      setLoginError(error.message)
    } finally {
      setLoginLoading(false)
    }
  }

  // =========================================
  // ADMIN LOGOUT
  // =========================================

  function handleLogout() {
    sessionStorage.removeItem('devos_admin_token')

    setToken(null)
    setPassword('')
    setShowPassword(false)
    setLoginError('')
    setActivePage('Overview')
  }

  // =========================================
  // FETCH LIVE PLATFORM STATISTICS
  // =========================================

  useEffect(() => {
    let cancelled = false

    async function fetchPlatforms() {
      setPlatformLoading(true)
      setPlatformError('')

      try {
        const response = await fetch(`${API}/api/platforms/all`)

        if (!response.ok) {
          throw new Error('Unable to fetch coding platform data')
        }

        const result = await response.json()

        if (result.status !== 'success' || !result.platforms) {
          throw new Error('Invalid platform response')
        }

        if (!cancelled) {
          setPlatforms(result.platforms)
          setPlatformFetchedAt(result.fetched_at || null)
        }
      } catch (error) {
        if (!cancelled) {
          setPlatformError(error.message)
        }
      } finally {
        if (!cancelled) {
          setPlatformLoading(false)
        }
      }
    }

    fetchPlatforms()

    return () => {
      cancelled = true
    }
  }, [])

  // =========================================
  // FETCH PUBLIC GITHUB INFORMATION
  // =========================================

  useEffect(() => {
    let cancelled = false

    async function fetchGitHub() {
      try {
        const githubUsername = 'mayankchanchlani4-wq'

        const response = await fetch(
          `${API}/api/github/${githubUsername}`
        )

        if (!response.ok) {
          throw new Error('Unable to fetch GitHub data')
        }

        const result = await response.json()

        if (!cancelled) {
          setGithubData(result)
        }
      } catch (error) {
        if (!cancelled) {
          setGithubError(error.message)
        }
      } finally {
        if (!cancelled) {
          setGithubLoading(false)
        }
      }
    }

    fetchGitHub()

    return () => {
      cancelled = true
    }
  }, [])

  // =========================================
  // CALCULATE VERIFIED TOTALS
  // =========================================

  const leetcodeSolved = getSolvedCount(platforms.leetcode)
  const codechefSolved = getSolvedCount(platforms.codechef)
  const codeforcesSolved = getSolvedCount(platforms.codeforces)

  const allPlatformTotalsAvailable = [
    leetcodeSolved,
    codechefSolved,
    codeforcesSolved
  ].every(value => value !== null)

  const combinedSolved = allPlatformTotalsAvailable
    ? leetcodeSolved + codechefSolved + codeforcesSolved
    : null

  // =========================================
  // SETTINGS PAGE
  // =========================================

  function renderSettings() {
    return (
      <section className="settings-page">

        <div className="settings-heading">
          <p className="settings-eyebrow">SYSTEM CONFIGURATION</p>
          <h1>Settings</h1>
          <p>Manage your DevOS account and administrator access.</p>
        </div>

        <div className="settings-card">

          <div className="settings-card-heading">
            <div>
              <span className="settings-icon">⚙</span>
              <h2>Administrator Access</h2>
            </div>

            <span className={`settings-status ${
              token ? 'online' : 'offline'
            }`}>
              {token ? 'ADMIN ACTIVE' : 'PUBLIC MODE'}
            </span>
          </div>

          {token ? (
            <div className="admin-session">

              <div className="admin-session-info">
                <div className="admin-session-avatar">A</div>

                <div>
                  <h3>Administrator</h3>
                  <p>Administrator session is active.</p>
                </div>
              </div>

              <p className="settings-description">
                Your administrator session is active.
                Private J.A.R.V.I.S features are available.
              </p>

              <button
                className="settings-logout-button"
                onClick={handleLogout}
              >
                LOG OUT
              </button>

            </div>
          ) : (
            <form
              className="settings-login-form"
              onSubmit={handleLogin}
            >

              <p className="settings-description">
                Enter your administrator password to access
                private DevOS features.
              </p>

              <label htmlFor="admin-password">
                Administrator Password
              </label>

              <div className="password-input-wrapper">

                <input
                  id="admin-password"
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={e => setPassword(e.target.value)}
                  placeholder="Enter administrator password"
                  autoComplete="current-password"
                  required
                />

                <button
                  type="button"
                  className="password-toggle"
                  onClick={() => setShowPassword(!showPassword)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                >
                  {showPassword ? '🙈' : '👁'}
                </button>

              </div>

              {loginError && (
                <p className="admin-login-error">{loginError}</p>
              )}

              <button
                type="submit"
                disabled={loginLoading}
                className="settings-login-button"
              >
                {loginLoading ? 'AUTHENTICATING...' : 'LOGIN AS ADMIN'}
              </button>

            </form>
          )}

        </div>

        <div className="settings-card">

          <div className="settings-card-heading">
            <div>
              <span className="settings-icon">✧</span>
              <h2>J.A.R.V.I.S Intelligence</h2>
            </div>
          </div>

          <p className="settings-description">
            J.A.R.V.I.S is a private administrator feature.
            {token
              ? ' You currently have access.'
              : ' Administrator login is required to access it.'}
          </p>

        </div>

      </section>
    )
  }

  // =========================================
  // DEDICATED CODING PLATFORM PAGES
  // =========================================

  function renderPlatformPage(platform) {
    const profile = platforms[platform]
    const loading = platformLoading
    const connected = profile?.status === 'success'

    const configs = {
      leetcode: {
        title: 'LeetCode',
        icon: '⌘',
        accent: '#f59e0b',
        description: 'Your algorithmic problem-solving performance.',
        cards: [
          {
            title: 'Problems Solved',
            value: getSolvedCount(profile),
            subtitle: 'Total accepted problems',
            icon: '✓'
          },
          {
            title: 'Contest Rating',
            value: profile?.contest_rating != null
              ? Math.round(profile.contest_rating)
              : '--',
            subtitle: 'Current contest rating',
            icon: '🏆'
          },
          {
            title: 'Profile Status',
            value: connected ? 'CONNECTED' : 'OFFLINE',
            subtitle: connected
              ? 'Live profile data'
              : 'Profile data unavailable',
            icon: '◉'
          }
        ]
      },

      codechef: {
        title: 'CodeChef',
        icon: '◈',
        accent: '#a78bfa',
        description: 'Your competitive programming performance.',
        cards: [
          {
            title: 'Problems Solved',
            value: getSolvedCount(profile),
            subtitle: 'Total solved problems',
            icon: '✓'
          },
          {
            title: 'Current Rating',
            value: profile?.rating ?? '--',
            subtitle: 'CodeChef rating',
            icon: '★'
          },
          {
            title: 'Star Level',
            value: profile?.stars ?? '--',
            subtitle: 'Current star category',
            icon: '✦'
          }
        ]
      },

      codeforces: {
        title: 'Codeforces',
        icon: '⚡',
        accent: '#38bdf8',
        description: 'Your competitive programming progress.',
        cards: [
          {
            title: 'Problems Solved',
            value: getSolvedCount(profile),
            subtitle: 'Total solved problems',
            icon: '✓'
          },
          {
            title: 'Current Rating',
            value: profile?.rating ?? '--',
            subtitle: 'Codeforces rating',
            icon: '★'
          },
          {
            title: 'Current Rank',
            value: profile?.rank ?? '--',
            subtitle: 'Competitive rank',
            icon: '◆'
          }
        ]
      }
    }

    const config = configs[platform]

    if (!config) return null

    return (
      <>
        <section className="welcome platform-welcome">
          <div>
            <p className="platform-eyebrow">CODING PLATFORM</p>

            <h1>
              <span className="platform-heading-icon">
                {config.icon}
              </span>
              {config.title}
            </h1>

            <p>{config.description}</p>
          </div>

          <span className={`platform-connection ${
            loading
              ? 'checking'
              : connected
                ? 'connected'
                : 'disconnected'
          }`}>
            <span className="platform-connection-dot" />

            {loading
              ? 'FETCHING DATA'
              : connected
                ? 'LIVE DATA'
                : 'UNAVAILABLE'}
          </span>
        </section>

        {platformError && (
          <section className="activity-section">
            <p>{platformError}</p>
          </section>
        )}

        <section className="stats-grid platform-stats-grid">

          {config.cards.map(card => (
            <StatCard
              key={card.title}
              title={card.title}
              value={
                loading
                  ? '...'
                  : card.value ?? '--'
              }
              subtitle={card.subtitle}
              icon={card.icon}
              accent={config.accent}
              loading={loading}
            />
          ))}

        </section>

        <section className="activity-section platform-info-section">
          <h2>{config.title} Overview</h2>

          <p>
            {connected
              ? 'Your profile statistics have been successfully retrieved.'
              : loading
                ? 'Connecting to your coding platform...'
                : 'Unable to retrieve profile statistics. Please try again later.'}
          </p>

          {!loading && connected && platformFetchedAt && (
            <p className="platform-updated">
              Last fetched: {new Date(platformFetchedAt).toLocaleString()}
            </p>
          )}
        </section>

        <section className="activity-section">
          <h2>Recent Activity</h2>

          <p>
            Submission history and platform-specific activity analytics
            will appear here once the activity data is connected.
          </p>

          <div className="activity-placeholder">
            {config.title.toUpperCase()} ACTIVITY MODULE
          </div>
        </section>
      </>
    )
  }

  // =========================================
  // PAGE RENDERING
  // =========================================

  function renderPage() {

    // J.A.R.V.I.S

    if (activePage === 'J.A.R.V.I.S') {
      if (!token) {
        return (
          <section className="activity-section">
            <h2>Administrator access required</h2>
            <p>Log in through Settings to access J.A.R.V.I.S.</p>
          </section>
        )
      }

      return <Jarvis token={token} />
    }

    // SETTINGS

    if (activePage === 'Settings') {
      return renderSettings()
    }

    // DSA TRACKER

    if (activePage === 'DSA Tracker') {
      return <DsaTracker />
    }

    // CODING ACTIVITY

    if (activePage === 'Coding Activity') {
      return <ActivityHeatmap />
    }

    // PLATFORM PAGES

    if (activePage === 'LeetCode') {
      return renderPlatformPage('leetcode')
    }

    if (activePage === 'CodeChef') {
      return renderPlatformPage('codechef')
    }

    if (activePage === 'Codeforces') {
      return renderPlatformPage('codeforces')
    }

    // OVERVIEW

    if (activePage === 'Overview') {
      return (
        <>

          <section className="welcome">
            <div>
              <h1>Developer Overview</h1>
              <p>Your progress. Your skills. Your journey.</p>
            </div>

            <button>+ Add Goal</button>
          </section>

          <section className="stats-grid">

            <StatCard
              title="LeetCode"
              value={
                platformLoading
                  ? '...'
                  : leetcodeSolved ?? '--'
              }
              subtitle={getPlatformSubtitle(
                platforms.leetcode,
                'leetcode'
              )}
              icon="⌘"
            />

            <StatCard
              title="CodeChef"
              value={
                platformLoading
                  ? '...'
                  : codechefSolved ?? '--'
              }
              subtitle={getPlatformSubtitle(
                platforms.codechef,
                'codechef'
              )}
              icon="◈"
            />

            <StatCard
              title="Codeforces"
              value={
                platformLoading
                  ? '...'
                  : codeforcesSolved ?? '--'
              }
              subtitle={getPlatformSubtitle(
                platforms.codeforces,
                'codeforces'
              )}
              icon="⚡"
            />

            <StatCard
              title="Combined Solved"
              value={
                platformLoading
                  ? '...'
                  : combinedSolved !== null
                    ? combinedSolved
                    : '--'
              }
              subtitle={
                combinedSolved !== null
                  ? 'Across all 3 platforms'
                  : 'Complete platform data required'
              }
              icon="◎"
            />

            <StatCard
              title="GitHub Repositories"
              value={
                githubLoading
                  ? '...'
                  : githubData
                    ? githubData.public_repos
                    : '--'
              }
              subtitle={
                githubData
                  ? `${githubData.followers} Followers`
                  : 'GitHub data unavailable'
              }
              icon="⌥"
            />

          </section>

          {platformError && (
            <section className="activity-section">
              <p>Platform connection issue: {platformError}</p>
            </section>
          )}

          {!platformLoading && (
            <section className="activity-section">
              <p>
                {platformFetchedAt
                  ? `Platform data last fetched: ${new Date(platformFetchedAt).toLocaleString()}`
                  : 'Platform data timestamp unavailable'}
              </p>
            </section>
          )}

          <GitHubStats
            data={githubData}
            loading={githubLoading}
            error={githubError}
          />

          <GitHubRepos />

          <section className="activity-section">
            <h2>Activity Overview</h2>
            <p>Your coding analytics will appear here.</p>

            <div className="activity-placeholder">
              ANALYTICS MODULE
            </div>
          </section>

          <ActivityHeatmap />

          <WeeklyChart />

        </>
      )
    }

    // OTHER PAGES

    return (
      <section className="activity-section">
        <h2>{activePage}</h2>
        <p>This module is coming soon.</p>
      </section>
    )
  }

  // =========================================
  // AUTHENTICATION LOADING
  // =========================================

  if (authChecking) {
    return (
      <div className="admin-auth-screen">
        <h1>DEVOS<span>.</span></h1>
        <p>VERIFYING SESSION...</p>
      </div>
    )
  }

  // =========================================
  // MAIN DASHBOARD
  // =========================================

  return (
    <div className="dashboard">

      <Sidebar
        activePage={activePage}
        setActivePage={setActivePage}
        isAdmin={Boolean(token)}
        onLogout={handleLogout}
      />

      <main className="main-content">
        <Topbar />
        {renderPage()}
      </main>

    </div>
  )
}

export default App
