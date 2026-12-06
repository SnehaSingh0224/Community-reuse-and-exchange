import "./Auth.css"
import api from "../api"
import { auth, hasFirebaseConfig } from "../firebase"
import { createUserWithEmailAndPassword, linkWithPhoneNumber, RecaptchaVerifier, sendEmailVerification, signOut, updateProfile } from "@firebase/auth"
import { useRef, useState } from "react"
import { Link } from "react-router-dom"

const Register = () => {
  const [form, setForm] = useState({ username: "", email: "", password: "", confirm_password: "", mobile: "", address: "" })
  const [verificationCode, setVerificationCode] = useState("")
  const [confirmation, setConfirmation] = useState(null)
  const [phoneVerified, setPhoneVerified] = useState(false)
  const [message, setMessage] = useState("")
  const [messageType, setMessageType] = useState("error")
  const [step, setStep] = useState("details")
  const [isSubmitting, setIsSubmitting] = useState(false)
  const recaptcha = useRef(null)

  const handleChange = (event) => {
    const { name, value } = event.target
    setForm((previous) => ({ ...previous, [name]: value }))
  }

  const showError = (text) => { setMessageType("error"); setMessage(text) }

  const startRegistration = async (event) => {
    event.preventDefault()
    setMessage("")
    if (!hasFirebaseConfig || !auth) {
      showError("Firebase account setup is still in progress. Sign-up will open as soon as it is connected.")
      return
    }
    if (form.password !== form.confirm_password) { showError("Those passwords don’t match yet."); return }
    if (form.password.length < 8) { showError("Use at least 8 characters for your password."); return }
    const phone = form.mobile.replace(/[\s()-]/g, "")
    if (!/^\+[1-9]\d{7,14}$/.test(phone)) { showError("Add your phone with its country code, like +91 98765 43210."); return }
    if (!form.username.trim() || !form.address.trim()) { showError("Add your name and neighbourhood so members know who they’re meeting."); return }

    setIsSubmitting(true)
    try {
      let user = auth.currentUser
      if (!user || user.email?.toLowerCase() !== form.email.trim().toLowerCase()) {
        const credential = await createUserWithEmailAndPassword(auth, form.email.trim(), form.password)
        user = credential.user
        await updateProfile(user, { displayName: form.username.trim() })
        try { await sendEmailVerification(user) } catch { /* Email can be resent from sign-in if needed. */ }
      }
      recaptcha.current?.clear()
      recaptcha.current = new RecaptchaVerifier(auth, "recaptcha-container", { size: "normal" })
      const result = await linkWithPhoneNumber(user, phone, recaptcha.current)
      setConfirmation(result)
      setStep("verify")
      setMessageType("success")
      setMessage(`A code is on its way to ${phone}. Standard SMS rates may apply.`)
    } catch (error) {
      const messages = {
        "auth/email-already-in-use": "There’s already an account for that email. Try signing in instead.",
        "auth/invalid-email": "That email address doesn’t look right yet.",
        "auth/weak-password": "Choose a longer password with at least 8 characters.",
        "auth/invalid-phone-number": "Check your country code and phone number, then try again.",
        "auth/too-many-requests": "Too many tries in a short time. Please wait a little and try again.",
        "auth/operation-not-allowed": "Phone verification isn’t enabled in Firebase yet. The project needs its phone sign-in provider and billing setup before SMS codes can be sent.",
      }
      showError(messages[error.code] || error.message || "We couldn't start registration. Please try again.")
    } finally {
      setIsSubmitting(false)
    }
  }

  const completeRegistration = async (event) => {
    event.preventDefault()
    if (!confirmation || !auth?.currentUser) return
    setIsSubmitting(true)
    setMessage("")
    try {
      if (!phoneVerified) {
        const credential = await confirmation.confirm(verificationCode.trim())
        await credential.user.getIdToken(true)
        setPhoneVerified(true)
      }
      const { data } = await api.post("/api/register/", {
        username: form.username.trim(),
        email: form.email.trim(),
        mobile: form.mobile.replace(/[\s()-]/g, ""),
        address: form.address.trim(),
      })
      if (data.error) throw new Error(data.error)
      await signOut(auth)
      setStep("complete")
      setMessageType("success")
      setMessage("Your email and phone are verified. Check your inbox to verify your email, then sign in after an admin approves your account.")
    } catch (error) {
      showError(error.response?.data?.error || error.message || "We couldn't finish creating your profile. Keep this page open and try again.")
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
          <h2>{step === "verify" ? "One last check" : step === "complete" ? "You're in the loop" : "Join the hub"}</h2>
          <p className="auth-intro">{step === "verify" ? "Confirm your phone to finish setting up your account." : step === "complete" ? "Two quick checks help keep the community safer." : "Create an account to discover, share, and exchange."}</p>
          {message && <p className={`auth-message ${messageType}`} role={messageType === "error" ? "alert" : "status"}>{message}</p>}

          {step === "details" && <form onSubmit={startRegistration} className="auth-form">
            <div className="auth-field"><label htmlFor="register-name">Full name</label><input id="register-name" name="username" type="text" value={form.username} autoComplete="name" placeholder="What should neighbours call you?" onChange={handleChange} required /></div>
            <div className="auth-field"><label htmlFor="register-email">Email address</label><input id="register-email" name="email" type="email" value={form.email} autoComplete="email" placeholder="you@example.com" onChange={handleChange} required /></div>
            <div className="auth-field"><label htmlFor="register-phone">Phone number</label><input id="register-phone" name="mobile" type="tel" inputMode="tel" value={form.mobile} autoComplete="tel" placeholder="+91 98765 43210" onChange={handleChange} required aria-describedby="phone-help" /><small id="phone-help">Include your country code. We’ll text a one-time code.</small></div>
            <div className="auth-field"><label htmlFor="register-address">Neighbourhood / area</label><input id="register-address" name="address" type="text" value={form.address} autoComplete="address-level2" placeholder="Your area, not your full street address" onChange={handleChange} required /></div>
            <div className="auth-two-fields">
              <div className="auth-field"><label htmlFor="register-password">Password</label><input id="register-password" name="password" type="password" value={form.password} autoComplete="new-password" placeholder="At least 8 characters" onChange={handleChange} minLength={8} required /></div>
              <div className="auth-field"><label htmlFor="register-confirm">Confirm password</label><input id="register-confirm" name="confirm_password" type="password" value={form.confirm_password} autoComplete="new-password" placeholder="Type it again" onChange={handleChange} minLength={8} required /></div>
            </div>
            <div id="recaptcha-container" />
            <button type="submit" className="auth-submit" disabled={isSubmitting}>{isSubmitting ? "Setting up your account…" : "Create account & verify phone"}<span aria-hidden="true">↗</span></button>
          </form>}

          {step === "verify" && <form onSubmit={completeRegistration} className="auth-form">
            <div className="auth-field"><label htmlFor="sms-code">6-digit SMS code</label><input id="sms-code" type="text" inputMode="numeric" autoComplete="one-time-code" value={verificationCode} onChange={(event) => setVerificationCode(event.target.value.replace(/\D/g, "").slice(0, 6))} placeholder="Enter the code" pattern="[0-9]{6}" minLength={6} maxLength={6} required /></div>
            <button type="submit" className="auth-submit" disabled={isSubmitting || verificationCode.length !== 6}>{isSubmitting ? "Verifying your number…" : "Verify phone & finish"}<span aria-hidden="true">↗</span></button>
            <button type="button" className="auth-inline-link" onClick={() => { recaptcha.current?.clear(); recaptcha.current = null; setConfirmation(null); setStep("details"); setMessage("") }}>Change my details</button>
          </form>}

          {step === "complete" && <div className="auth-complete"><span aria-hidden="true">✓</span><Link to="/login" className="auth-submit">Go to sign in <span aria-hidden="true">↗</span></Link></div>}
          <p className="auth-switch">Already part of the hub? <Link to="/login">Sign in</Link></p>
          <p className="auth-security"><span aria-hidden="true">✳</span> We verify email and phone to help keep your account yours.</p>
        </section>
      </main>
      <footer className="auth-footer"><span>Exchange<span>Hub</span></span><span>Good things go around.</span></footer>
    </>
  )
}

export default Register
