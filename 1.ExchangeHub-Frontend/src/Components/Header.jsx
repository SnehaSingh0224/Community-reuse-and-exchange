import { NavLink, useLocation, useNavigate } from "react-router-dom"
import { useEffect, useState } from "react"
import { signOut } from "@firebase/auth"
import { auth } from "../firebase"
import "./Header.css"

const Header = () => {
  const location = useLocation()
  const navigate = useNavigate()
  const [session, setSession] = useState({ username: "", role: "" })

  useEffect(() => {
    setSession({ username: localStorage.getItem("username") || "", role: localStorage.getItem("role") || "" })
  }, [location.pathname])

  const handleLogout = async () => {
    try { if (auth) await signOut(auth) } finally {
      localStorage.removeItem("username")
      localStorage.removeItem("role")
      localStorage.removeItem("adminChatToken")
      setSession({ username: "", role: "" })
      navigate("/")
    }
  }

  return (
    <header className="site-header">
      <NavLink to="/" className="brand-wrap" aria-label="ExchangeHub home">
        <span className="brand-mark" aria-hidden="true">↗</span>
        <span className="brand-copy"><span className="brand-name">Exchange<span>Hub</span></span><small>GOOD THINGS GO AROUND</small></span>
      </NavLink>
      <nav className="components" aria-label="Main navigation">
        <NavLink to="/" end>Home</NavLink>
        {session.role === "user" && <NavLink to="/user">Marketplace</NavLink>}
        {session.role === "admin" && <NavLink to="/admin">Admin</NavLink>}
        {session.username ? <button type="button" onClick={handleLogout}>Sign out</button> : <>
          <NavLink to="/login">Sign in</NavLink>
          <NavLink to="/register" className="nav-join">Join the hub <span aria-hidden="true">↗</span></NavLink>
        </>}
      </nav>
    </header>
  )
}

export default Header
