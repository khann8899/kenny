import { useState } from 'react'
import { useAuth } from '../context/AuthContext'
import { useKenny } from '../hooks/useKenny'
import SignalPanel from '../components/SignalPanel'
import Controls from '../components/Controls'
import AdminPanel from '../components/AdminPanel'

export default function Dashboard() {
  const { user, logout } = useAuth()
  const { data, connected, send } = useKenny()
  const [activeTab, setActiveTab] = useState('signal')
  const isAdmin = user?.role === 'admin'
  const state = data?.state
  const signal = state?.last_signal
  const position = data?.position
  const cooldown = data?.cooldown
  const statusMsg = state?.status_message ?? ''

  const sigColor = { LONG: '#c8a84b', SHORT: '#8b2020', FLAT: '#4a4a3a' }[signal?.type] ?? '#4a4a3a'

  const getStatusColor = (msg) => {
    if (!msg) return 'var(--muted)'
    const m = msg.toLowerCase()
    if (m.includes('opened') || m.includes('tp')) return '#6b9a4a'
    if (m.includes('closed') || m.includes('sl') || m.includes('failed') || m.includes('⚠')) return '#8b2020'
    if (m.includes('cooldown') || m.includes('signal')) return '#c8a84b'
    if (m.includes('running')) return '#6b9a4a'
    return 'var(--muted)'
  }

  const tabs = [
    { id: 'signal', label: 'SIGNAL INTEL' },
    { id: 'controls', label: 'COMMAND CENTER' },
    ...(isAdmin ? [{ id: 'admin', label: 'ADMIN PANEL' }] : []),
  ]

  return (
    <div className="dashboard">
      <div className="dash-bg">
        <div className="bg-grid" />
        <div className="bg-scan" />
        {[...Array(6)].map((_, i) => (
          <div key={i} className={`bg-particle p${i}`} />
        ))}
      </div>

      <header className="dash-header">
        <div className="header-left">
          <div className={`status-orb ${connected ? 'orb-live' : 'orb-dead'}`} />
          <div className="header-brand">
            <span className="brand-name">KENNY</span>
            <span className="brand-sub">SURVEY CORPS INTELLIGENCE</span>
          </div>
        </div>

        <div className="header-center">
          <div className="price-display">
            <span className="price-label">BTC/USDT</span>
            <span className="price-val">
              {state?.current_price
                ? `$${state.current_price.toLocaleString('en-US', { minimumFractionDigits: 2 })}`
                : '—'}
            </span>
          </div>
        </div>

        <div className="header-right">
          <div className="header-info">
            <span className="info-item">{connected ? '● ONLINE' : '○ OFFLINE'}</span>
            <span className="info-item">{state?.running ? '▶ RUNNING' : '■ STOPPED'}</span>
          </div>
          <div className="user-badge">
            <span className="user-name">{user?.username?.toUpperCase()}</span>
            <span className="user-role">{isAdmin ? 'COMMANDER' : 'OPERATIVE'}</span>
          </div>
          <button className="logout-btn" onClick={logout}>RETREAT</button>
        </div>
      </header>

      <div className="signal-banner" style={{ borderColor: sigColor }}>
        <div className="banner-left">
          <div className="signal-indicator" style={{ background: sigColor }}>
            <span className="signal-text">{signal?.type ?? 'FLAT'}</span>
          </div>
          <div className="signal-reason">{signal?.reason ?? 'Awaiting market conditions...'}</div>
        </div>
        <div className="banner-right">
          {position && (
            <div className="position-display">
              <span className="pos-label">POSITION</span>
              <span className="pos-side" style={{ color: position.side === 'LONG' ? '#c8a84b' : '#8b2020' }}>
                {position.side} @ ${position.entry?.toLocaleString()}
              </span>
              <span className="pos-pnl" style={{ color: (position.unrealized_pnl ?? 0) >= 0 ? '#c8a84b' : '#8b2020' }}>
                {(position.unrealized_pnl ?? 0) >= 0 ? '+' : ''}${(position.unrealized_pnl ?? 0).toFixed(4)}
              </span>
            </div>
          )}
          {cooldown?.active && (
            <div className="cooldown-display">
              <span className="cd-icon">⏳</span>
              <span className="cd-text">COOLDOWN {cooldown.minutes_remaining}m</span>
            </div>
          )}
          <div className="balance-display">
            <span className="bal-label">BALANCE</span>
            <span className="bal-val">${(state?.binance_balance?.total ?? 0).toFixed(2)}</span>
          </div>
        </div>
      </div>

      {statusMsg && (
        <div className="status-bar" style={{ borderLeftColor: getStatusColor(statusMsg) }}>
          <span className="sb-icon" style={{ color: getStatusColor(statusMsg) }}>⚡</span>
          <span className="sb-text">{statusMsg}</span>
          <span className="sb-time">
            {state?.last_update
              ? new Date(state.last_update * 1000).toLocaleTimeString()
              : ''}
          </span>
        </div>
      )}

      <main className="dash-main">
        <div className="tab-bar">
          {tabs.map(tab => (
            <button
              key={tab.id}
              className={`tab-btn ${activeTab === tab.id ? 'tab-active' : ''}`}
              onClick={() => setActiveTab(tab.id)}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="tab-content">
          {activeTab === 'signal' && <SignalPanel data={data} />}
          {activeTab === 'controls' && <Controls data={data} send={send} connected={connected} isAdmin={isAdmin} />}
          {activeTab === 'admin' && isAdmin && <AdminPanel />}
        </div>
      </main>
    </div>
  )
}
