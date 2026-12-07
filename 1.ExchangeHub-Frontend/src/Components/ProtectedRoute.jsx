import { Navigate } from "react-router-dom"
import { onAuthStateChanged } from "@firebase/auth"
import { useEffect, useState } from "react"
import { auth } from "../firebase"

const ProtectedRoute = ({ requiredRole, children }) => {
  const [state, setState] = useState(auth ? "loading" : "signed-out")

  useEffect(() => {
    if (!auth) {
      return undefined
    }
    const unsubscribe = onAuthStateChanged(auth, (user) => {
      const role = localStorage.getItem("role")
      setState(user && role === requiredRole ? "ready" : "signed-out")
    })
    return unsubscribe
  }, [requiredRole])

  if (state === "loading") return <main className="route-loading" aria-live="polite">Opening your community space…</main>
  if (state !== "ready") return <Navigate to="/login" replace />
  return children
}

export default ProtectedRoute
