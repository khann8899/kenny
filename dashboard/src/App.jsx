import { AuthProvider, useAuth } from './context/AuthContext'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'

function AppInner() {
  const { user, loading } = useAuth()
  if (loading) return (
    <div className="loading-screen">
      <div className="loading-emblem">⚔</div>
      <div className="loading-text">INITIALIZING SURVEY CORPS...</div>
    </div>
  )
  return user ? <Dashboard /> : <Login />
}

export default function App() {
  return <AuthProvider><AppInner /></AuthProvider>
}
