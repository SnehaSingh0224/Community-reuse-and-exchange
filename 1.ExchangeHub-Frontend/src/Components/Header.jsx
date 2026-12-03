import "./Header.css"
import { NavLink } from "react-router-dom"

const Header = () => {
  return (
    <header className="site-header">
      <div className="brand-wrap">
        <div className="brand-mark">♻️</div>
        <div className="brand-copy">
          <span className="brand-name">ExchangeHub</span>
          <small>Community Reuse & Exchange</small>
        </div>
      </div>

      <nav className="components" aria-label="Main navigation">
        <NavLink to="/" end>Home</NavLink>
        <NavLink to="/register">Register</NavLink>
        <NavLink to="/login">Login</NavLink>
      </nav>
    </header>
  )
}

export default Header