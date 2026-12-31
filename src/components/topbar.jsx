
import { useEffect, useState } from 'react'

function Topbar() {
  const [now, setNow] = useState(() => new Date())

  useEffect(() => {
    const timer = setInterval(() => {
      setNow(new Date())
    }, 1000)

    return () => clearInterval(timer)
  }, [])

  const time = now.toLocaleTimeString('en-IN', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false
  })

  const date = now.toLocaleDateString('en-IN', {
    weekday: 'short',
    day: '2-digit',
    month: 'short',
    year: 'numeric'
  })

  return (
    <header className="topbar">
      <div className="topbar-context">
        <span className="topbar-context-label">DEVOS</span>
        <span className="topbar-context-divider">/</span>
        <span className="topbar-context-name">COMMAND CENTER</span>
      </div>

      <div className="topbar-right">
        <div className="topbar-system">
          <span className="status-dot" />
          <span>INTERFACE ACTIVE</span>
        </div>

        <div className="topbar-divider" />

        <div className="topbar-clock">
          <span className="topbar-time">{time}</span>
          <span className="topbar-date">{date}</span>
        </div>
      </div>
    </header>
  )
}

export default Topbar
