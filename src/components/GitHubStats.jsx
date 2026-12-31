
function GitHubStats({ data, loading, error }) {
  if (loading) return <p>Loading GitHub data...</p>
  if (error) return <p>{error}</p>
  if (!data) return null

  return (
    <section className="stat-card">
      <h2>GitHub Profile</h2>

      <div style={{
        display: 'flex',
        alignItems: 'center',
        gap: '15px'
      }}>
        <img
          src={data.avatar}
          alt="GitHub avatar"
          width="55"
          style={{ borderRadius: '50%' }}
        />

        <div>
          <h3>{data.name || data.username}</h3>
          <p>@{data.username}</p>
        </div>
      </div>

      <h3>{data.public_repos} Public Repositories</h3>

      <p>
        {data.followers} Followers · {data.following} Following
      </p>

      <a href={data.profile_url} target="_blank" rel="noreferrer">
        View GitHub Profile
      </a>
    </section>
  )
}

export default GitHubStats
