import { useCallback, useEffect, useState } from 'react'
import { NavLink, Navigate, Route, Routes } from 'react-router-dom'
import { CalendarDays, CreditCard, LayoutDashboard, LogOut, Settings } from 'lucide-react'
import { api, type User } from './api'
import { CatalogProvider } from './catalog'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import Monthly from './pages/Monthly'
import Cards from './pages/Cards'
import SettingsPage from './pages/Settings'

export default function App() {
  const [user, setUser] = useState<User | null | undefined>(undefined)

  const loadUser = useCallback(() => {
    api.auth.me().then(setUser).catch(() => setUser(null))
  }, [])

  useEffect(() => {
    loadUser()
    const onUnauthorized = () => setUser(null)
    window.addEventListener('sf:unauthorized', onUnauthorized)
    return () => window.removeEventListener('sf:unauthorized', onUnauthorized)
  }, [loadUser])

  if (user === undefined) return <div className="splash"><img src="/share-icon.svg" alt="" /></div>

  if (user === null) {
    return (
      <Routes>
        <Route path="/login" element={<Login onLogin={loadUser} />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    )
  }

  const logout = async () => {
    await api.auth.logout().catch(() => undefined)
    setUser(null)
  }

  const tabs = [
    { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
    { to: '/mensal', label: 'Mensal', icon: CalendarDays, end: false },
    { to: '/cartoes', label: 'Cartões', icon: CreditCard, end: false },
    { to: '/cadastros', label: 'Cadastros', icon: Settings, end: false },
  ]

  return (
    <CatalogProvider>
      <div className="app">
        <div className="hero-bg" aria-hidden="true" />
        <header className="topbar">
          <div className="brand">
            <img src="/share-icon.svg" alt="" />
            <span>Share</span>
          </div>
          <nav className="tabs">
            {tabs.map(({ to, label, icon: Icon, end }) => (
              <NavLink key={to} to={to} end={end} className={({ isActive }) => `tab${isActive ? ' active' : ''}`}>
                <Icon size={18} />
                <span>{label}</span>
              </NavLink>
            ))}
          </nav>
          <div className="user">
            {user.picture ? (
              <img src={user.picture} alt="" referrerPolicy="no-referrer" />
            ) : (
              <span className="avatar">{user.name.charAt(0).toUpperCase()}</span>
            )}
            <span className="user-name">{user.name.split(' ')[0]}</span>
            <button className="icon-btn on-dark" title="Sair" onClick={logout}>
              <LogOut size={18} />
            </button>
          </div>
        </header>
        <main className="content">
          <Routes>
            <Route path="/" element={<Dashboard firstName={user.name.split(' ')[0]} />} />
            <Route path="/mensal" element={<Monthly />} />
            <Route path="/mensal/:ym" element={<Monthly />} />
            <Route path="/cartoes" element={<Cards />} />
            <Route path="/cartoes/:ym" element={<Cards />} />
            <Route path="/cadastros" element={<SettingsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
      </div>
    </CatalogProvider>
  )
}
