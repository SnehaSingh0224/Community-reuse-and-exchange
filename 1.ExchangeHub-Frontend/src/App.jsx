import './App.css'
import {Routes,Route,useLocation} from "react-router-dom"
import Header from './Components/Header'
import Home from './Components/Home'
import Register from './Components/Register'
import Login from './Components/Login'
import User from './Components/User'
import Admin from './Components/Admin'
import ProtectedRoute from './Components/ProtectedRoute'
import Footer from './Components/Footer'
function App() {
  const location = useLocation();
  const hideHeaderRoutes = ["/woner"];
  return (<>
      {!hideHeaderRoutes.includes(location.pathname) && <Header/>}
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/register" element={<Register />} />
      <Route path="/login" element={<Login />} />
      <Route path="/admin" element={<ProtectedRoute requiredRole="admin"><Admin /></ProtectedRoute>} />
      <Route path="/user" element={<ProtectedRoute requiredRole="user"><User /></ProtectedRoute>} />
    </Routes> 
    <Footer />
  </>
  )
}

export default App
