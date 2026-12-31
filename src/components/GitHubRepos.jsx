
import { useEffect, useState } from 'react'
import { API } from '../config.js'
import './GitHubRepos.css'

function GitHubRepos() {
  const [repos, setRepos] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    async function fetchRepos() {
      try {
        const profiles = JSON.parse(
          localStorage.getItem('devos-platforms')
        ) || {}

        const username = profiles.github || 'mayankchanchlani4-wq'

        const response = await fetch(
          `${API}/api/github/${encodeURIComponent(username)}/repos`
        )

        if (!response.ok) {
          throw new Error('Unable to load repositories')
        }

        const data = await response.json()
        setRepos(data)
      } catch (err) {
        setError(err.message)
      } finally {
        setLoading(false)
      }
    }

    fetchRepos()
  }, [])

  return (
    <section className="repos-section">
      <div className="repos-heading">
        <div>
          <h2>GitHub Repositories</h2>
          <p>Your recently updated projects</p>
        </div>
        <span>LIVE DATA</span>
      </div>

      {loading && <p>Loading repositories...</p>}
      {error && <p>{error}</p>}

      {!loading && !error && repos.length === 0 && (
        <p>No public repositories found.</p>
      )}

      <div className="repos-grid">
        {repos.map(repo => (
          <div className="repo-card" key={repo.name}>
            <div className="repo-title">
              <span>◈</span>
              <a href={repo.url} target="_blank" rel="noreferrer">
                {repo.name}
              </a>
            </div>

            <p className="repo-description">
              {repo.description || 'No description available.'}
            </p>

            <div className="repo-meta">
              <span>{repo.language || 'Not specified'}</span>
              <span>★ {repo.stars}</span>
              <span>⑂ {repo.forks}</span>
            </div>
          </div>
        ))}
      </div>
    </section>
  )
}

export default GitHubRepos
