import "./Auth.css"
import api, { apiConfigured } from "../api"
import { auth, hasFirebaseConfig } from "../firebase"
import { linkWithCredential, PhoneAuthProvider, RecaptchaVerifier, reload, sendEmailVerification, sendPasswordResetEmail, signInWithEmailAndPassword, signOut } from "@firebase/auth"
import { useState } from "react"
import { Link, useNavigate } from "react-router-dom"

const Login = () => {
  const navigate = useNavigate()
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [message, setMessage] = useState("")
  const [messageType, setMessageType] = useState("error")
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [step, setStep] = useState("credentials")
  const [mobile, setMobile] = useState("")
  const [verificationCode, setVerificationCode] = useState("")
  const [verificationId, setVerificationId] = useState("")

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

      if (!credential.user.phoneNumber) {
        setStep("phone")
        setMessageType("success")
        setMessage("Add and verify your mobile number to finish signing in.")
        return
      }
      await completeLogin()
    } catch (error) {
      const backendError = error.response?.data?.error
      const isBackendFailure = error.response && !backendError
      setMessage(backendError || (isBackendFailure
        ? "Your sign-in details were accepted, but ExchangeHub couldn't load your account. Please try again shortly."
        : "We couldn't sign you in. Check your password or use Forgot password? to choose a new one."))
      if (error.response?.status) await signOut(auth).catch(() => {})
    } finally {
      setIsSubmitting(false)
    }
  }

  const sendPhoneCode = async (event) => {
    event.preventDefault()
    setMessage("")
    const normalizedPhone = mobile.replace(/[\s()-]/g, "")
    if (!/^\+[1-9]\d{7,14}$/.test(normalizedPhone)) {
      setMessage("Enter your mobile number with its country code, such as +91 98765 43210.")
      return
    }
    setIsSubmitting(true)
    let verifier
    try {
      verifier = new RecaptchaVerifier(auth, "login-phone-recaptcha", { size: "invisible" })
      const provider = new PhoneAuthProvider(auth)
      const id = await provider.verifyPhoneNumber(normalizedPhone, verifier)
      setVerificationId(id)
      setStep("code")
      setMessageType("success")
      setMessage("We sent a verification code to your phone. Enter it below to finish signing in.")
    } catch (error) {
      const messages = {
        "auth/invalid-phone-number": "Check your country code and phone number, then try again.",
        "auth/too-many-requests": "Too many tries in a short time. Please wait a little and try again.",
      }
      setMessage(messages[error.code] || error.message || "We couldn't send a phone verification code.")
    } finally {
      if (verifier) await verifier.clear().catch(() => {})
      setIsSubmitting(false)
    }
  }

  const confirmPhoneCode = async (event) => {
    event.preventDefault()
    setMessage("")
    if (!verificationId || !auth?.currentUser) {
      setStep("credentials")
      setMessage("Your verification session expired. Sign in again to continue.")
      return
    }
    setIsSubmitting(true)
    try {
      const credential = PhoneAuthProvider.credential(verificationId, verificationCode.trim())
      await linkWithCredential(auth.currentUser, credential)
      await completeLogin()
    } catch (error) {
      const messages = {
        "auth/invalid-verification-code": "That code doesn’t look right. Check the SMS and try again.",
        "auth/code-expired": "That code has expired. Sign in again to request a fresh one.",
        "auth/credential-already-in-use": "That phone number is linked to a different account. Use another number or contact support.",
        "auth/too-many-requests": "Too many tries in a short time. Please wait a little and try again.",
      }
      setMessage(messages[error.code] || error.response?.data?.error || error.message || "We couldn't verify your phone. Please try again.")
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
      setMessage("Account verification is being connected. Please try again when setup is complete.")
      return
    }
    try {
      await sendPasswordResetEmail(auth, email.trim())
      setMessageType("success")
      setMessage("If an account matches that email, a password reset link is on its way.")
    } catch {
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
          {step === "credentials" && <form onSubmit={handleSubmit} className="auth-form">
            <div className="auth-field"><label htmlFor="login-email">Email address</label><input id="login-email" type="email" name="email" value={email} autoComplete="email" placeholder="you@example.com" onChange={(event) => setEmail(event.target.value)} required /></div>
            <div className="auth-field"><label htmlFor="login-password">Password</label><input id="login-password" type="password" name="password" value={password} autoComplete="current-password" placeholder="Your password" onChange={(event) => setPassword(event.target.value)} required minLength={8} /></div>
            <button type="button" className="auth-inline-link" onClick={handleReset}>Forgot password?</button>
            <button type="submit" className="auth-submit" disabled={isSubmitting}>{isSubmitting ? "Checking your account…" : "Sign in"}<span aria-hidden="true">↗</span></button>
          </form>}
          {step === "phone" && <form onSubmit={sendPhoneCode} className="auth-form">
            <div className="auth-field"><label htmlFor="login-mobile">Mobile number</label><input id="login-mobile" type="tel" name="mobile" value={mobile} autoComplete="tel" placeholder="+91 98765 43210 (include country code)" onChange={(event) => setMobile(event.target.value)} required /></div>
            <div id="login-phone-recaptcha" />
            <button type="submit" className="auth-submit" disabled={isSubmitting}>{isSubmitting ? "Sending verification code…" : "Send verification code"}<span aria-hidden="true">↗</span></button>
            <button type="button" className="auth-inline-link" onClick={() => { setStep("credentials"); setMessage("") }}>Back to sign in</button>
          </form>}
          {step === "code" && <form onSubmit={confirmPhoneCode} className="auth-form">
            <div className="auth-field"><label htmlFor="login-code">Phone verification code</label><input id="login-code" type="text" inputMode="numeric" autoComplete="one-time-code" value={verificationCode} onChange={(event) => setVerificationCode(event.target.value.replace(/\D/g, "").slice(0, 6))} placeholder="6-digit code" minLength={6} maxLength={6} required /></div>
            <button type="submit" className="auth-submit" disabled={isSubmitting || verificationCode.length !== 6}>{isSubmitting ? "Verifying your number…" : "Confirm phone number"}<span aria-hidden="true">↗</span></button>
            <button type="button" className="auth-inline-link" onClick={() => { setStep("phone"); setVerificationId(""); setVerificationCode(""); setMessage("") }}>Use a different number</button>
          </form>}
          <p className="auth-switch">New to the neighbourhood? <Link to="/register">Create an account</Link></p>
          <p className="auth-security"><span aria-hidden="true">✳</span> Verified email and phone are required to sign in. SMS availability follows Firebase’s project limits.</p>
        </section>
      </main>
      <footer className="auth-footer"><span>Exchange<span>Hub</span></span><span>Good things go around.</span></footer>
    </>
  )
}

export default Login
