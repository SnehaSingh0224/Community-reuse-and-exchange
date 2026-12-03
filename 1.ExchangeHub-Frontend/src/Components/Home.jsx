import "./Home.css"
import { NavLink } from "react-router-dom"

const Home = () => {
  const highlights = [
    { value: "500+", label: "Items exchanged" },
    { value: "180", label: "Neighbourhood listings" },
    { value: "92%", label: "Waste reduced" }
  ]

  const features = [
    {
      title: "Share with ease",
      text: "List unused items in minutes and help your community find what they need.",
      icon: "📦"
    },
    {
      title: "Exchange locally",
      text: "Swap goods with nearby neighbours and keep useful products in circulation.",
      icon: "🤝"
    },
    {
      title: "Build sustainability",
      text: "Reduce landfill waste and create a more resourceful, connected neighbourhood.",
      icon: "🌱"
    }
  ]

  return (
    <>
      <main className="home-page">
        <section className="hero-section">
          <div className="hero-copy">
            <span className="eyebrow">Sustainable living starts at home</span>
            <h1>Give items a second life in your community.</h1>
            <p>
              The Community Reuse & Exchange Hub helps neighbours share, exchange, and request
              useful items instead of throwing them away.
            </p>

            <div className="cta-row">
              <NavLink to="/register" className="primary-btn">Join the Hub</NavLink>
              <NavLink to="/login" className="secondary-btn">Sign In</NavLink>
              <NavLink to="/login" className="admin-login-btn">Admin Login</NavLink>
            </div>

            <div className="stats-row">
              {highlights.map((item) => (
                <div key={item.label} className="stat-box">
                  <strong>{item.value}</strong>
                  <span>{item.label}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="hero-panel" aria-label="Community exchange preview">
            <div className="mini-card card-top">
              <span className="chip success">Live nearby</span>
              <h3>Shared this week</h3>
              <ul>
                <li>Bookshelves</li>
                <li>Garden tools</li>
                <li>Kids toys</li>
              </ul>
            </div>

            <div className="mini-card card-bottom">
              <div className="status-row">
                <span className="dot" />
                <span>12 new requests</span>
              </div>
              <strong>5 items matched today</strong>
            </div>
          </div>
        </section>

        <section className="features-section">
          <div className="section-heading">
            <span className="eyebrow">Why it matters</span>
            <h2>Smarter sharing for a greener neighbourhood</h2>
          </div>

          <div className="feature-grid">
            {features.map((feature) => (
              <article key={feature.title} className="feature-card">
                <div className="feature-icon">{feature.icon}</div>
                <h3>{feature.title}</h3>
                <p>{feature.text}</p>
              </article>
            ))}
          </div>
        </section>
      </main>

      <footer className="site-footer">
        <h4>&copy; 2025 All Rights Reserved SAK Informatics</h4>
      </footer>
    </>
  )
}

export default Home