import { Link } from "react-router-dom"
import "./Footer.css"

const Footer = () => (
  <footer className="site-footer">
    <div className="footer-main">
      <div className="footer-about">
        <Link to="/" className="footer-brand" aria-label="ExchangeHub home">
          <span className="footer-mark" aria-hidden="true">↗</span>
          <span>Exchange<span>Hub</span></span>
        </Link>
        <p>Good things deserve another round. Share what you no longer need and help useful things find a new home nearby.</p>
      </div>

      <nav className="footer-links" aria-label="Explore ExchangeHub">
        <h2>Explore</h2>
        <Link to="/">Home</Link>
        <Link to="/login">Find an item</Link>
        <Link to="/register">Share an item</Link>
      </nav>

      <div className="footer-safety">
        <span className="footer-safety-icon" aria-hidden="true">✳</span>
        <div>
          <h2>Thoughtful sharing</h2>
          <p>Listing photos are screened before they go public. Automated checks can miss things, so please report anything that looks unsafe.</p>
        </div>
      </div>
    </div>

    <div className="footer-bottom">
      <span>© {new Date().getFullYear()} ExchangeHub</span>
      <span>Made for good things going around.</span>
      <Link to="/login">Sign in to your account <span aria-hidden="true">↗</span></Link>
    </div>
  </footer>
)

export default Footer
