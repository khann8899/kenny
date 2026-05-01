import { useState, useEffect } from 'react'
import { useAuth } from '../context/AuthContext'

export default function AdminPanel() {
  const { getToken } = useAuth()
  const [users, setUsers] = useState([])
  const [newUsername, setNewUsername] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [msg, setMsg] = useState('')
  const [error, setError] = useState('')

  const headers = { 'Authorization': `Bearer ${getToken()}`, 'Content-Type': 'application/json' }

  const loadUsers = async () => {
    try {
      const res = await fetch('/api/admin/users', { headers })
      setUsers(await res.json())
    } catch {}
  }

  useEffect(() => { loadUsers() }, [])

  const invite = async () => {
    if (!newUsername || !newPassword) { setError('Fill in both fields'); return }
    try {
      const res = await fetch('/api/admin/invite', {
        method: 'POST', headers,
        body: JSON.stringify({ username: newUsername, password: newPassword })
      })
      if (!res.ok) { const d = await res.json(); throw new Error(d.detail); }
      setMsg(`User ${newUsername} invited successfully`)
      setNewUsername(''); setNewPassword('')
      loadUsers()
    } catch (e) { setError(e.message) }
    setTimeout(() => { setMsg(''); setError('') }, 3000)
  }

  const remove = async (userId, username) => {
    if (!confirm(`Remove operative ${username}?`)) return
    try {
      await fetch(`/api/admin/users/${userId}`, { method: 'DELETE', headers })
      setMsg(`${username} removed`)
      loadUsers()
    } catch { setError('Failed to remove user') }
    setTimeout(() => { setMsg(''); setError('') }, 3000)
  }

  return (
    <div className="admin-panel">
      <div className="admin-header">
        <span className="ah-icon">⚔</span>
        <span>OPERATIVE MANAGEMENT</span>
      </div>

      {/* User list */}
      <div className="control-section">
        <div className="section-header">◈ ACTIVE OPERATIVES</div>
        <div className="users-list">
          {users.map(u => (
            <div key={u.id} className="user-row">
              <div className="user-info">
                <span className="u-icon">{u.role === 'admin' ? '★' : '◆'}</span>
                <span className="u-name">{u.username}</span>
                <span className={`u-role ${u.role === 'admin' ? 'role-admin' : 'role-viewer'}`}>
                  {u.role === 'admin' ? 'COMMANDER' : 'OPERATIVE'}
                </span>
              </div>
              {u.role !== 'admin' && (
                <button className="remove-btn" onClick={() => remove(u.id, u.username)}>
                  DISCHARGE
                </button>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* Invite */}
      <div className="control-section">
        <div className="section-header">◈ ENLIST NEW OPERATIVE</div>
        <div className="invite-form">
          <input
            className="invite-input" type="text"
            placeholder="Operative username"
            value={newUsername} onChange={e => setNewUsername(e.target.value)}
          />
          <input
            className="invite-input" type="password"
            placeholder="Access code"
            value={newPassword} onChange={e => setNewPassword(e.target.value)}
          />
          <button className="invite-btn" onClick={invite}>ENLIST</button>
        </div>
        {msg && <div className="admin-success">✓ {msg}</div>}
        {error && <div className="admin-error">⚠ {error}</div>}
      </div>
    </div>
  )
}
