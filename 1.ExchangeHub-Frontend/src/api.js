import axios from "axios"
import { auth, authReady } from "./firebase"

export const apiConfigured = Boolean(import.meta.env.VITE_API_URL)
const api = axios.create({ baseURL: import.meta.env.VITE_API_URL || "" })

api.interceptors.request.use(async (config) => {
  if (auth) {
    await authReady
    const user = auth.currentUser
    if (user) {
      config.headers = config.headers || {}
      config.headers.Authorization = `Bearer ${await user.getIdToken()}`
    }
  }
  return config
})

export default api
