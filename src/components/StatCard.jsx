
function StatCard({
  title,
  value,
  subtitle,
  icon,
  accent = '#19d9a5',
  trend,
  loading = false
}) {
  return (
    <div
      className="stat-card"
      style={{ '--card-accent': accent }}
    >
      <div className="stat-top">
        <span className="stat-title">{title}</span>
        <span className="stat-icon">{icon}</span>
      </div>

      <div className="stat-value">
        <h2>
          {loading ? '...' : value ?? '--'}
        </h2>

        {trend && (
          <span className="stat-trend">
            {trend}
          </span>
        )}
      </div>

      <p className="stat-subtitle">
        {subtitle}
      </p>
    </div>
  )
}

export default StatCard
