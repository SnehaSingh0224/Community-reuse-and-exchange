import "./Auth.css"
import api, { apiConfigured } from "../api"
import { auth, hasFirebaseConfig } from "../firebase"
import { createUserWithEmailAndPassword, linkWithCredential, PhoneAuthProvider, RecaptchaVerifier, sendEmailVerification, signOut, updateProfile } from "@firebase/auth"
import { useState } from "react"
import { Link } from "react-router-dom"

const Register = () => {
  const [form, setForm] = useState({ username: "", email: "", mobile: "", password: "", confirm_password: "", address: "" })
  const [message, setMessage] = useState("")
  const [messageType, setMessageType] = useState("error")
  const [step, setStep] = useState("details")
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [verificationId, setVerificationId] = useState("")
  const [verificationCode, setVerificationCode] = useState("")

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
    if (!/^\+[1-9]\d{7,14}$/.test(form.mobile.replace(/[\s()-]/g, ""))) { showError("Enter your mobile number with its country code, such as +91 98765 43210."); return }

    setIsSubmitting(true)
    let verifier
    try {
      let user = auth.currentUser
      if (!user || user.email?.toLowerCase() !== form.email.trim().toLowerCase()) {
        const credential = await createUserWithEmailAndPassword(auth, form.email.trim(), form.password)
        user = credential.user
        await updateProfile(user, { displayName: form.username.trim() })
      }
      verifier = new RecaptchaVerifier(auth, "phone-recaptcha", { size: "invisible" })
      const provider = new PhoneAuthProvider(auth)
      const id = await provider.verifyPhoneNumber(form.mobile.replace(/[\s()-]/g, ""), verifier)
      setVerificationId(id)
      setStep("phone")
      setMessageType("success")
      setMessage("We sent a verification code to your phone. Enter it below to finish creating your account.")
    } catch (error) {
      const messages = {
        "auth/email-already-in-use": "There’s already an account for that email. Try signing in instead.",
        "auth/invalid-email": "That email address doesn’t look right yet.",
        "auth/weak-password": "Choose a longer password with at least 8 characters.",
        "auth/invalid-phone-number": "Check your country code and phone number, then try again.",
        "auth/too-many-requests": "Too many tries in a short time. Please wait a little and try again.",
      }
      showError(messages[error.code] || error.message || "We couldn't start registration. Please try again.")
    } finally {
      if (verifier) await verifier.clear().catch(() => {})
      setIsSubmitting(false)
    }
  }

  const finishRegistration = async (event) => {
    event.preventDefault()
    setMessage("")
    if (!auth?.currentUser || !verificationId) { showError("Your verification session expired. Please start again."); setStep("details"); return }
    setIsSubmitting(true)
    try {
      const credential = PhoneAuthProvider.credential(verificationId, verificationCode.trim())
      const { user } = await linkWithCredential(auth.currentUser, credential)
      await updateProfile(user, { displayName: form.username.trim() })
      if (!user.emailVerified) await sendEmailVerification(user)
      const { data } = await api.post("/api/register/", {
        username: form.username.trim(),
        email: form.email.trim(),
        mobile: user.phoneNumber || "",
        address: form.address.trim(),
      })
      if (!data?.success) throw new Error(data?.error || "The ExchangeHub backend is not ready yet.")
      await signOut(auth)
      setStep("complete")
      setMessageType("success")
      setMessage("Your phone is verified. Check your inbox for the email verification link, then sign in; your profile will wait for admin approval.")
    } catch (error) {
      const messages = {
        "auth/invalid-verification-code": "That code doesn’t look right. Check the SMS and try again.",
        "auth/code-expired": "That code has expired. Start again to request a fresh one.",
        "auth/credential-already-in-use": "That phone number is already linked to an ExchangeHub account.",
        "auth/too-many-requests": "Too many tries in a short time. Please wait a little and try again.",
      }
      showError(messages[error.code] || error.response?.data?.error || error.message || "We couldn't verify your phone. Please try again.")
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
          <p className="auth-intro">{step === "complete" ? "Verify your email, then sign in to join the exchange." : "Create an account to discover, share, and exchange."}</p>
          {message && <p className={`auth-message ${messageType}`} role={messageType === "error" ? "alert" : "status"}>{message}</p>}

          {step === "details" && <form onSubmit={startRegistration} className="auth-form">
            <div className="auth-field"><label htmlFor="register-name">Full name</label><input id="register-name" name="username" type="text" value={form.username} autoComplete="name" placeholder="What should neighbours call you?" onChange={handleChange} required /></div>
            <div className="auth-field"><label htmlFor="register-email">Email address</label><input id="register-email" name="email" type="email" value={form.email} autoComplete="email" placeholder="you@example.com" onChange={handleChange} required /></div>
            <div className="auth-field"><label htmlFor="register-mobile">Mobile number</label><input id="register-mobile" name="mobile" type="tel" value={form.mobile} autoComplete="tel" placeholder="+91 98765 43210 (include country code)" onChange={handleChange} required aria-describedby="phone-help" /><small id="phone-help">We’ll send a one-time code to verify this number.</small></div>
            <div className="auth-field"><label htmlFor="register-address">Neighbourhood / area</label><input id="register-address" name="address" type="text" value={form.address} autoComplete="address-level2" placeholder="Your area, not your full street address" onChange={handleChange} required /></div>
            <div className="auth-two-fields">
              <div className="auth-field"><label htmlFor="register-password">Password</label><input id="register-password" name="password" type="password" value={form.password} autoComplete="new-password" placeholder="At least 8 characters" onChange={handleChange} minLength={8} required /></div>
              <div className="auth-field"><label htmlFor="register-confirm">Confirm password</label><input id="register-confirm" name="confirm_password" type="password" value={form.confirm_password} autoComplete="new-password" placeholder="Type it again" onChange={handleChange} minLength={8} required /></div>
            </div>
            <div id="phone-recaptcha" />
            <button type="submit" className="auth-submit" disabled={isSubmitting}>{isSubmitting ? "Sending verification code…" : "Verify phone & join"}<span aria-hidden="true">↗</span></button>
          </form>}

          {step === "phone" && <form onSubmit={finishRegistration} className="auth-form">
            <div className="auth-field"><label htmlFor="register-code">Phone verification code</label><input id="register-code" name="verificationCode" type="text" inputMode="numeric" autoComplete="one-time-code" value={verificationCode} onChange={(event) => setVerificationCode(event.target.value.replace(/\D/g, "").slice(0, 6))} placeholder="6-digit code" minLength={6} maxLength={6} required /></div>
            <button type="submit" className="auth-submit" disabled={isSubmitting || verificationCode.length !== 6}>{isSubmitting ? "Verifying your number…" : "Confirm phone number"}<span aria-hidden="true">↗</span></button>
            <button type="button" className="auth-inline-link" onClick={() => { setStep("details"); setVerificationId(""); setVerificationCode(""); setMessage("") }}>Use a different number</button>
          </form>}

          {step === "complete" && <div className="auth-complete"><span aria-hidden="true">✓</span><Link to="/login" className="auth-submit">Go to sign in <span aria-hidden="true">↗</span></Link></div>}
          <p className="auth-switch">Already part of the hub? <Link to="/login">Sign in</Link></p>
          <p className="auth-security"><span aria-hidden="true">✳</span> Verify both your phone number and email before signing in. SMS availability follows Firebase’s project limits.</p>
        </section>
      </main>
      <footer className="auth-footer"><span>Exchange<span>Hub</span></span><span>Good things go around.</span></footer>
    </>
  )
}

export default Register
