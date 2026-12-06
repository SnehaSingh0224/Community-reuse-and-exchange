import { initializeApp } from "@firebase/app"
import { getAuth, onAuthStateChanged } from "@firebase/auth"

const config = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY,
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN,
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID,
  appId: import.meta.env.VITE_FIREBASE_APP_ID,
}

export const hasFirebaseConfig = Object.values(config).every(Boolean)
const app = hasFirebaseConfig ? initializeApp(config) : null
export const auth = app ? getAuth(app) : null

export const authReady = auth
  ? new Promise((resolve) => {
      const unsubscribe = onAuthStateChanged(auth, (user) => {
        unsubscribe()
        resolve(user)
      })
    })
  : Promise.resolve(null)
