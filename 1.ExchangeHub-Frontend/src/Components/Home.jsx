import { useEffect, useMemo, useState } from "react"
import { NavLink } from "react-router-dom"
import api from "../api"
import "./Home.css"

const accents = ["book", "chair", "plant"]
const symbols = { book: "▤", chair: "⌂", plant: "✳" }
const imageSource = (path) => path?.startsWith("http") ? path : path ? `${import.meta.env.VITE_API_URL || ""}${path}` : ""

const Home = () => {
  const [items, setItems] = useState([])
  const [loadState, setLoadState] = useState("loading")

  useEffect(() => {
    let active = true
    api.get("/api/items/")
      .then(({ data }) => {
        if (!active) return
        setItems(data.items || [])
        setLoadState("ready")
      })
      .catch(() => active && setLoadState("offline"))
    return () => { active = false }
  }, [])

  const featuredItems = useMemo(() => items.slice(0, 3), [items])
  const categories = useMemo(() => new Set(items.map((item) => {
    const name = `${item.item_name || ""} ${item.description || ""}`.toLowerCase()
    if (/book|novel|textbook/.test(name)) return "Books"
    if (/plant|pot|garden/.test(name)) return "Garden"
    if (/chair|table|sofa|desk|shelf/.test(name)) return "Home"
    if (/shirt|dress|jacket|shoe/.test(name)) return "Clothing"
    return "Everyday finds"
  })), [items])

  return (
    <>
      <main className="home-page">
        <section className="hero-section">
          <div className="hero-copy">
            <span className="eyebrow"><i aria-hidden="true" /> A little less waste. A lot more community.</span>
            <h1>Good things<br /><em>go around.</em></h1>
            <p className="hero-description">
              The things you no longer need could be exactly what someone nearby is looking for.
              Pass them on, find a new favourite, and keep useful things in use.
            </p>
            <div className="cta-row">
              <NavLink to="/register" className="primary-btn">Find your people <span aria-hidden="true">↗</span></NavLink>
              <NavLink to="/login" className="secondary-btn">I already have an account</NavLink>
            </div>
            <div className="community-proof">
              <span className="proof-mark" aria-hidden="true">✳</span>
              <span><strong>{loadState === "ready" ? items.length : "—"}</strong> {loadState === "ready" ? "things looking for a new home" : "local listings"}</span>
              <span className="proof-divider" />
              <span>{loadState === "offline" ? "Community listings are temporarily unavailable" : `${categories.size} ${categories.size === 1 ? "kind" : "kinds"} of everyday finds`}</span>
            </div>
          </div>

          <div className="hero-art" aria-label="A snapshot of useful things being shared">
            <div className="art-orbit orbit-one" />
            <div className="art-orbit orbit-two" />
            <div className="art-label"><span className="art-dot" /> YOUR NEIGHBOURHOOD, IN CIRCULATION</div>
            <div className="art-center"><span>↗</span><small>GOOD THINGS<br />GO AROUND</small></div>
            <article className="float-card float-card-top">
              <span className="float-icon coral">▤</span>
              <span><strong>Read. Return. Repeat.</strong><small>Stories deserve another reader.</small></span>
            </article>
            <article className="float-card float-card-side">
              <span className="float-icon lime">✳</span>
              <span><strong>Grow together</strong><small>Share a little green.</small></span>
            </article>
            <article className="float-card float-card-bottom">
              <span className="float-icon blue">⌂</span>
              <span><strong>Room for a new story</strong><small>Find something close by.</small></span>
            </article>
            <span className="art-spark spark-a">✳</span><span className="art-spark spark-b">✳</span>
          </div>
        </section>

        <section className="how-section" aria-labelledby="how-title">
          <div className="section-kicker">A better kind of marketplace</div>
          <div className="section-title-row">
            <h2 id="how-title">Small swaps. <em>Real impact.</em></h2>
            <p>Good for your space, your neighbours, and the things already made.</p>
          </div>
          <div className="steps-grid">
            <article className="step-card">
              <span className="step-number">01</span><span className="step-icon icon-orange">↗</span>
              <h3>Pass it on</h3><p>List something useful that deserves a second chapter.</p>
            </article>
            <article className="step-card step-card-featured">
              <span className="step-number">02</span><span className="step-icon icon-lime">⌕</span>
              <h3>Find your next</h3><p>Discover everyday essentials shared by people nearby.</p>
            </article>
            <article className="step-card">
              <span className="step-number">03</span><span className="step-icon icon-blue">♡</span>
              <h3>Keep it local</h3><p>Meet your community and keep good things in circulation.</p>
            </article>
          </div>
        </section>

        <section className="discover-section">
          <div className="discover-heading">
            <div><div className="section-kicker">The latest from your neighbours</div><h2>Ready for <em>another round.</em></h2></div>
            <NavLink to="/login" className="text-link">Explore all listings <span aria-hidden="true">↗</span></NavLink>
          </div>
          {featuredItems.length > 0 ? (
            <div className="listing-grid">
              {featuredItems.map((item, index) => (
                <article className="listing-card" key={item.id || `${item.item_name}-${index}`}>
                  <div className={`listing-visual ${accents[index % accents.length]}`}>
                    {item.image_url ? <img src={imageSource(item.image_url)} alt={item.item_name} loading="lazy" /> : <span aria-hidden="true">{symbols[accents[index % accents.length]]}</span>}
                    <span className="listing-tag">{item.listing_type === "rent" ? "FOR A WHILE" : "PASSING IT ON"}</span>
                  </div>
                  <div className="listing-info"><div><h3>{item.item_name}</h3><p>Shared by {item.username || "a neighbour"}</p></div><strong>₹{Number(item.price || 0).toLocaleString("en-IN")}{item.listing_type === "rent" ? <small> / day</small> : null}</strong></div>
                </article>
              ))}
            </div>
          ) : (
            <div className="empty-discover">
              <span aria-hidden="true">✳</span><div><strong>{loadState === "offline" ? "We’ll be right here when the hub is connected." : "The first good thing starts with you."}</strong><p>{loadState === "ready" ? "Join the community and share something useful." : "Sign in to see what's going around your neighbourhood."}</p></div>
              <NavLink to={loadState === "ready" ? "/register" : "/login"}>{loadState === "ready" ? "List the first item ↗" : "Sign in ↗"}</NavLink>
            </div>
          )}
        </section>

        <section className="closing-banner">
          <div><span className="section-kicker">Your shelf has a story to tell</span><h2>Make room for<br /><em>what comes next.</em></h2></div>
          <NavLink to="/register" className="closing-cta">Join the exchange <span aria-hidden="true">↗</span></NavLink>
          <span className="banner-flower" aria-hidden="true">✳</span>
        </section>
      </main>

      <footer className="site-footer"><span className="footer-brand">Exchange<span>Hub</span></span><span>Made for good things going around.</span><span>© {new Date().getFullYear()} ExchangeHub</span></footer>
    </>
  )
}

export default Home
