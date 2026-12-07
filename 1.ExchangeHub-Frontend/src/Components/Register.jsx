import "./Auth.css"
import api, { apiConfigured } from "../api"
import { auth, hasFirebaseConfig } from "../firebase"
import { createUserWithEmailAndPassword, sendEmailVerification, signOut, updateProfile } from "@firebase/auth"
import { useState } from "react"
import { Link } from "react-router-dom"

const Register = () => {
  const [form, setForm] = useState({ username: "", email: "", mobile: "", password: "", confirm_password: "", address: "" })
  const [message, setMessage] = useState("")
  const [messageType, setMessageType] = useState("error")
  const [step, setStep] = useState("details")
  const [isSubmitting, setIsSubmitting] = useState(false)

  const handleChange = (event) => {
    const { name, value } = event.target
    setForm((previous) => ({ ...previous, [name]: value }))
  }

  const showError = (text) => { setMessageType("error"); setMessage(text) }

  const startRegistration = async (event) => {
    event.preventDefault()
    setMessage("")
    if (!hasFirebaseConfig || !auth || !apiConfigured) {
      showError("Account setup is still in progress. Sign-up will open when the ExchangeHub backend is connected.")
      return
    }
    if (form.password !== form.confirm_password) { showError("Those passwords don’t match yet."); return }
    if (form.password.length < 8) { showError("Use at least 8 characters for your password."); return }
    if (!form.username.trim() || !form.address.trim()) { showError("Add your name and neighbourhood so members know who they’re meeting."); return }
    const mobile = form.mobile.replace(/[\s()-]/g, "")
    if (mobile && !/^\+[1-9]\d{7,14}$/.test(mobile)) { showError("If you add a contact number, include its country code, such as +91 98765 43210."); return }

    setIsSubmitting(true)
    try {
      let user = auth.currentUser
      if (!user || user.email?.toLowerCase() !== form.email.trim().toLowerCase()) {
        const credential = await createUserWithEmailAndPassword(auth, form.email.trim(), form.password)
        user = credential.user
      }
      await updateProfile(user, { displayName: form.username.trim() })
      const { data } = await api.post("/api/register/", {
        username: form.username.trim(),
        email: form.email.trim(),
        mobile,
        address: form.address.trim(),
      })
      if (!data?.success) throw new Error(data?.error || "The ExchangeHub backend is not ready yet.")
      await sendEmailVerification(user)
      await signOut(auth)
      setStep("complete")
      setMessageType("success")
      setMessage("Your account is ready. Check your inbox for the email verification link, then sign in. Your profile will wait for admin approval.")
    } catch (error) {
      const messages = {
        "auth/email-already-in-use": "There’s already an account for that email. Try signing in instead.",
        "auth/invalid-email": "That email address doesn’t look right yet.",
        "auth/weak-password": "Choose a longer password with at least 8 characters.",
        "auth/too-many-requests": "Too many tries in a short time. Please wait a little and try again.",
      }
      showError(messages[error.code] || error.response?.data?.error || error.message || "We couldn't start registration. Please try again.")
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <>
      <main className="auth-page register-auth-page">
        <section className="auth-story register-story">
          <span className="auth-story-mark" aria-hidden="true">✳</span>
          <span className="auth-overline">A NEW CHAPTER STARTS HERE</span>
          <h1>Pass it on.<br />Find your <em>next.</em></h1>
          <p>Join neighbours making useful things useful again. Your community is a good place to start.</p>
          <div className="auth-story-note"><span>♡</span><strong>More sharing.<br />Less stuff going to waste.</strong></div>
          <span className="auth-story-flower" aria-hidden="true">✳</span>
        </section>

        <section className="auth-card register-card">
          <span className="auth-kicker">YOUR NEIGHBOURHOOD EXCHANGE</span>
          <h2>{step === "complete" ? "You're in the loop" : "Join the hub"}</h2>
          <p className="auth-intro">{step === "complete" ? "Verify your email, then sign in to join the exchange." : "Create an account to discover, share, and exchange."}</p>
          {message && <p className={`auth-message ${messageType}`} role={messageType === "error" ? "alert" : "status"}>{message}</p>}

          {step === "details" && <form onSubmit={startRegistration} className="auth-form">
            <div className="auth-field"><label htmlFor="register-name">Full name</label><input id="register-name" name="username" type="text" value={form.username} autoComplete="name" placeholder="What should neighbours call you?" onChange={handleChange} required /></div>
            <div className="auth-field"><label htmlFor="register-email">Email address</label><input id="register-email" name="email" type="email" value={form.email} autoComplete="email" placeholder="you@example.com" onChange={handleChange} required /></div>
            <div className="auth-field"><label htmlFor="register-mobile">Optional contact number</label><input id="register-mobile" name="mobile" type="tel" value={form.mobile} autoComplete="tel" placeholder="+91 98765 43210" onChange={handleChange} aria-describedby="phone-help" /><small id="phone-help">No SMS code is sent. This number is shared with an exchange partner only after a request is approved.</small></div>
            <div className="auth-field"><label htmlFor="register-address">Neighbourhood / area</label><input id="register-address" name="address" type="text" value={form.address} autoComplete="address-level2" placeholder="Your area, not your full street address" onChange={handleChange} required /></div>
            <div className="auth-two-fields">
              <div className="auth-field"><label htmlFor="register-password">Password</label><input id="register-password" name="password" type="password" value={form.password} autoComplete="new-password" placeholder="At least 8 characters" onChange={handleChange} minLength={8} required /></div>
              <div className="auth-field"><label htmlFor="register-confirm">Confirm password</label><input id="register-confirm" name="confirm_password" type="password" value={form.confirm_password} autoComplete="new-password" placeholder="Type it again" onChange={handleChange} minLength={8} required /></div>
            </div>
            <button type="submit" className="auth-submit" disabled={isSubmitting}>{isSubmitting ? "Creating your account…" : "Create account"}<span aria-hidden="true">↗</span></button>
          </form>}

          {step === "complete" && <div className="auth-complete"><span aria-hidden="true">✓</span><Link to="/login" className="auth-submit">Go to sign in <span aria-hidden="true">↗</span></Link></div>}
          <p className="auth-switch">Already part of the hub? <Link to="/login">Sign in</Link></p>
          <p className="auth-security"><span aria-hidden="true">✳</span> Email verification protects your account. Phone contact details are optional.</p>
        </section>
      </main>
      <footer className="auth-footer"><span>Exchange<span>Hub</span></span><span>Good things go around.</span></footer>
    </>
  )
}

export default Register
