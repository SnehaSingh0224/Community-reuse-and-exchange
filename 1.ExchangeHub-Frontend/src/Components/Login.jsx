import "./Auth.css"
import api, { apiConfigured } from "../api"
import { auth, hasFirebaseConfig } from "../firebase"
import { reload, sendEmailVerification, sendPasswordResetEmail, signInWithEmailAndPassword, signOut } from "@firebase/auth"
import { useState } from "react"
import { Link, useNavigate } from "react-router-dom"

const Login = () => {
  const navigate = useNavigate()
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [message, setMessage] = useState("")
  const [messageType, setMessageType] = useState("error")
  const [isSubmitting, setIsSubmitting] = useState(false)

  const completeLogin = async () => {
    const { data } = await api.post("/api/login/", { email: auth.currentUser.email })
    localStorage.setItem("username", data.username)
    localStorage.setItem("role", data.role)
    localStorage.removeItem("adminChatToken")
    navigate(data.role === "admin" ? "/admin" : "/user")
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    setMessage("")
    if (!hasFirebaseConfig || !auth || !apiConfigured) {
      setMessage("Account setup is still in progress. Sign-in will open when the ExchangeHub backend is connected.")
      return
    }
    setIsSubmitting(true)
    try {
      const credential = await signInWithEmailAndPassword(auth, email.trim(), password)
      await reload(credential.user)
      if (!credential.user.emailVerified) {
        await sendEmailVerification(credential.user)
        await signOut(auth)
        setMessageType("success")
        setMessage("Please verify your email using the link we just sent, then sign in again.")
        return
      }
      await completeLogin()
    } catch (error) {
      const backendError = error.response?.data?.error
      const isBackendFailure = error.response && !backendError
      setMessageType("error")
      setMessage(backendError || (isBackendFailure
        ? "Your sign-in details were accepted, but ExchangeHub couldn't load your account. Please try again shortly."
        : "We couldn't sign you in. Check your password or use Forgot password? to choose a new one."))
      if (error.response?.status) await signOut(auth).catch(() => {})
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleReset = async () => {
    setMessage("")
    if (!email.trim()) {
      setMessage("Enter your email first, and we’ll send a password reset link.")
      return
    }
    if (!auth) {
      setMessage("Account setup is still in progress. Please try again when it is ready.")
      return
    }
    try {
      await sendPasswordResetEmail(auth, email.trim())
      setMessageType("success")
      setMessage("If an account matches that email, a password reset link is on its way.")
    } catch {
      setMessageType("error")
      setMessage("We couldn't send a reset link right now. Please try again in a moment.")
    }
  }

  return (
    <>
      <main className="auth-page">
        <section className="auth-story">
          <span className="auth-story-mark" aria-hidden="true">✳</span>
          <span className="auth-overline">WELCOME BACK</span>
          <h1>Good things<br />are going <em>around.</em></h1>
          <p>Pick up where your community left off. The next useful find might be just around the corner.</p>
          <div className="auth-story-note"><span>↗</span><strong>One neighbour's extra<br />is another's just right.</strong></div>
          <span className="auth-story-flower" aria-hidden="true">✳</span>
        </section>
        <section className="auth-card">
          <span className="auth-kicker">YOUR COMMUNITY HUB</span>
          <h2>Sign in</h2>
          <p className="auth-intro">Your next good find is waiting.</p>
          {message && <p className={`auth-message ${messageType}`} role={messageType === "error" ? "alert" : "status"}>{message}</p>}
          <form onSubmit={handleSubmit} className="auth-form">
            <div className="auth-field"><label htmlFor="login-email">Email address</label><input id="login-email" type="email" name="email" value={email} autoComplete="email" placeholder="you@example.com" onChange={(event) => setEmail(event.target.value)} required /></div>
            <div className="auth-field"><label htmlFor="login-password">Password</label><input id="login-password" type="password" name="password" value={password} autoComplete="current-password" placeholder="Your password" onChange={(event) => setPassword(event.target.value)} required minLength={8} /></div>
            <button type="button" className="auth-inline-link" onClick={handleReset}>Forgot password?</button>
            <button type="submit" className="auth-submit" disabled={isSubmitting}>{isSubmitting ? "Checking your account…" : "Sign in"}<span aria-hidden="true">↗</span></button>
          </form>
          <p className="auth-switch">New to the neighbourhood? <Link to="/register">Create an account</Link></p>
          <p className="auth-security"><span aria-hidden="true">✳</span> Sign-in requires a verified email address. Phone numbers are optional contact details.</p>
        </section>
      </main>
      <footer className="auth-footer"><span>Exchange<span>Hub</span></span><span>Good things go around.</span></footer>
    </>
  )
}

export default Login
