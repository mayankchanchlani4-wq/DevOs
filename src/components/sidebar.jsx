
function Sidebar({ activePage, setActivePage, isAdmin, onLogout }) {
  const sections = [
    {
      label: 'WORKSPACE',
      items: [
        { name: 'Overview', icon: '⌂' }
      ]
    },
    {
      label: 'CODING PLATFORMS',
      items: [
        { name: 'LeetCode', icon: '◉' },
        { name: 'CodeChef', icon: '◈' },
        { name: 'Codeforces', icon: 'ϟ' }
      ]
    },
    {
      label: 'PRODUCTIVITY',
      items: [
        { name: 'Coding Activity', icon: '▦' },
        { name: 'DSA Tracker', icon: '⌘' },
        { name: 'Skills', icon: '◇' },
        { name: 'Goals', icon: '◎' },
        { name: 'Projects', icon: '▣' }
      ]
    }
  ]

  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-mark">
          <span>D</span>
          <i />
        </div>

        <div className="brand-copy">
          <h2>DEVOS<span>.</span></h2>
          <small>PERSONAL COMMAND CENTER</small>
        </div>
      </div>

      <div className="sidebar-system">
        <span className="sidebar-system-dot" />
        <span>STARK SYSTEMS</span>
        <span className="sidebar-system-version">V1.0</span>
      </div>

      <div className="sidebar-content">
        {sections.map(section => (
          <div className="sidebar-section" key={section.label}>
            <p className="menu-label">{section.label}</p>

            <nav aria-label={section.label}>
              {section.items.map(item => (
                <button
                  key={item.name}
                  type="button"
                  title={item.name}
                  aria-current={activePage === item.name ? 'page' : undefined}
                  className={`menu-item ${
                    activePage === item.name ? 'active' : ''
                  }`}
                  onClick={() => setActivePage(item.name)}
                >
                  <span className="menu-icon">{item.icon}</span>
                  <span className="menu-text">{item.name}</span>

                  {activePage === item.name && (
                    <span className="active-indicator" />
                  )}
                </button>
              ))}
            </nav>
          </div>
        ))}

        {isAdmin && (
          <div className="sidebar-section admin-navigation">
            <p className="menu-label">PRIVATE SYSTEMS</p>

            <nav aria-label="Administrator navigation">
              <button
                type="button"
                aria-current={
                  activePage === 'J.A.R.V.I.S' ? 'page' : undefined
                }
                className={`menu-item jarvis-menu-item ${
                  activePage === 'J.A.R.V.I.S' ? 'active' : ''
                }`}
                onClick={() => setActivePage('J.A.R.V.I.S')}
              >
                <span className="menu-icon">✧</span>
                <span className="menu-text">J.A.R.V.I.S</span>
                <span className="jarvis-dot" />
              </button>
            </nav>
          </div>
        )}
      </div>

      <div className="sidebar-footer">
        <button
          type="button"
          className={`menu-item settings-item ${
            activePage === 'Settings' ? 'active' : ''
          }`}
          onClick={() => setActivePage('Settings')}
        >
          <span className="menu-icon">⚙</span>
          <span className="menu-text">Settings</span>
        </button>

        <div className="profile-section">
          <div className="avatar">M</div>

          <div className="profile-info">
            <strong>Developer</strong>
            <p>{isAdmin ? 'Administrator' : 'Workspace Member'}</p>
          </div>

          {isAdmin && (
            <button
              type="button"
              className="logout-button"
              onClick={onLogout}
              title="Logout"
              aria-label="Log out"
            >
              ↗
            </button>
          )}
        </div>

        <div className="sidebar-footer-caption">
          ENGINEERED FOR PROGRESS
        </div>
      </div>
    </aside>
  )
}

export default Sidebar
