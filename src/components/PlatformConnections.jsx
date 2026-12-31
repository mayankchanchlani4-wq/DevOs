
import { useState } from 'react'
import './PlatformConnections.css'

function PlatformConnections() {
  const [usernames, setUsernames] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem('devos-platforms')) || {
        leetcode: '',
        codechef: '',
        codeforces: '',
        github: ''
      }
    } catch {
      return {
        leetcode: '',
        codechef: '',
        codeforces: '',
        github: ''
      }
    }
  })

  const [saved, setSaved] = useState(false)

  const platforms = [
    { id: 'leetcode', name: 'LeetCode', placeholder: 'Enter LeetCode username' },
    { id: 'codechef', name: 'CodeChef', placeholder: 'Enter CodeChef username' },
    { id: 'codeforces', name: 'Codeforces', placeholder: 'Enter Codeforces handle' },
    { id: 'github', name: 'GitHub', placeholder: 'Enter GitHub username' }
  ]

  function handleChange(event) {
    const { name, value } = event.target

    setUsernames(prev => ({
      ...prev,
      [name]: value
    }))

    setSaved(false)
  }

  function handleSave(event) {
    event.preventDefault()
    localStorage.setItem('devos-platforms', JSON.stringify(usernames))
    setSaved(true)
  }

  return (
    <section className="connections-section">
      <div className="connections-heading">
        <div>
          <h2>Platform Connections</h2>
          <p>Manage your coding profiles</p>
        </div>
        <span className="connection-tag">PROFILE SETTINGS</span>
      </div>

      <form onSubmit={handleSave}>
        <div className="connection-grid">
          {platforms.map(platform => (
            <div className="connection-field" key={platform.id}>
              <label htmlFor={platform.id}>{platform.name}</label>

              <input
                id={platform.id}
                name={platform.id}
                value={usernames[platform.id]}
                onChange={handleChange}
                placeholder={platform.placeholder}
              />

              <span className="connection-status">
                {usernames[platform.id].trim()
                  ? 'Username saved locally'
                  : 'Not configured'}
              </span>
            </div>
          ))}
        </div>

        <div className="connection-actions">
          <button type="submit">Save Profiles</button>
          {saved && <span>Profiles saved successfully!</span>}
        </div>
      </form>
    </section>
  )
}

export default PlatformConnections
