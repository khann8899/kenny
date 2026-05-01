import { useState } from 'react'
import { useAuth } from '../context/AuthContext'

export default function Login() {
  const { login } = useAuth()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [agreed, setAgreed] = useState(false)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [showTnC, setShowTnC] = useState(false)

  const handleLogin = async (e) => {
    e.preventDefault()
    if (!agreed) { setError('You must accept the Terms & Conditions'); return }
    setLoading(true)
    setError('')
    try {
      await login(username, password)
    } catch {
      setError('Invalid username or password')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="login-page">
      <div className="login-bg">
        <div className="wall-layer wall-1" />
        <div className="wall-layer wall-2" />
        <div className="wall-layer wall-3" />
        <div className="scan-line" />
      </div>
      <div className="wings-watermark">⚔</div>

      <div className="login-container">
        <div className="login-emblem">
          <div className="emblem-ring">
            <div className="emblem-inner">⚔</div>
          </div>
        </div>

        <div className="login-header">
          <h1 className="login-title">KENNY</h1>
          <p className="login-subtitle">SURVEY CORPS INTELLIGENCE SYSTEM</p>
          <div className="login-divider"><span>RESTRICTED ACCESS</span></div>
        </div>

        <form className="login-form" onSubmit={handleLogin}>
          <div className="field-group">
            <label className="field-label">OPERATIVE ID</label>
            <div className="input-wrap">
              <span className="input-icon">◈</span>
              <input className="login-input" type="text" placeholder="Enter username"
                value={username} onChange={e => setUsername(e.target.value)} required autoComplete="username" />
            </div>
          </div>

          <div className="field-group">
            <label className="field-label">ACCESS CODE</label>
            <div className="input-wrap">
              <span className="input-icon">◈</span>
              <input className="login-input" type="password" placeholder="Enter password"
                value={password} onChange={e => setPassword(e.target.value)} required autoComplete="current-password" />
            </div>
          </div>

          <div className="tnc-row">
            <div className="tnc-check" onClick={() => setAgreed(!agreed)}>
              <div className={`check-box ${agreed ? 'checked' : ''}`}>{agreed && <span>✓</span>}</div>
              <span className="tnc-text">
                I accept the{' '}
                <button type="button" className="tnc-link" onClick={e => { e.stopPropagation(); setShowTnC(true) }}>
                  Terms & Conditions
                </button>
              </span>
            </div>
          </div>

          {error && <div className="login-error">⚠ {error}</div>}

          <button className={`login-btn ${loading ? 'loading' : ''}`} type="submit" disabled={loading}>
            {loading
              ? <span className="btn-loading"><span className="spinner" />AUTHENTICATING...</span>
              : <span>ENTER THE WALLS</span>}
          </button>
        </form>

        <div className="login-footer">
          <span>KENNY v2.0</span>
          <span>BTC/USDT PERPETUAL</span>
          <span>SURVEY CORPS</span>
        </div>
      </div>

      {showTnC && (
        <div className="modal-overlay" onClick={() => setShowTnC(false)}>
          <div className="modal-box tnc-modal" onClick={e => e.stopPropagation()}>
            <div className="modal-header">
              <span>TERMS & CONDITIONS</span>
              <button className="modal-close" onClick={() => setShowTnC(false)}>✕</button>
            </div>
            <div className="tnc-body">

              <div className="tnc-intro">
                <p>Welcome. Before you get excited and start pressing buttons, read this carefully.</p>
              </div>

              <div className="tnc-section">
                <div className="tnc-num">01</div>
                <div className="tnc-content">
                  <h3>You Are Responsible for Your Money</h3>
                  <p>This system deals with BTC futures trading. That means risk. Real risk.</p>
                  <p>If you're not mentally prepared to see your balance go down (possibly a lot), close this page and go drink water.</p>
                  <div className="tnc-rule">
                    <span className="rule-icon">⚠</span>
                    <span>Never use money you are not ready to lose entirely. Yes, entirely. Not "a bit." Not "I hope not." Completely.</span>
                  </div>
                </div>
              </div>

              <div className="tnc-section">
                <div className="tnc-num">02</div>
                <div className="tnc-content">
                  <h3>This Is Not Magic</h3>
                  <p>This bot is not your financial savior. It does not print money. It does not guarantee profits.</p>
                  <p>If you think this is a shortcut to getting rich, you're already on the wrong path.</p>
                  <div className="tnc-list">
                    <div className="tnc-item"><span>◈</span> Understand the logic</div>
                    <div className="tnc-item"><span>◈</span> Understand the risk</div>
                    <div className="tnc-item"><span>◈</span> Understand the position</div>
                  </div>
                  <p>If you don't understand why a trade exists, maybe don't take it.</p>
                </div>
              </div>

              <div className="tnc-section">
                <div className="tnc-num">03</div>
                <div className="tnc-content">
                  <h3>Education &gt; Blind Following</h3>
                  <p>Signals are provided for informational and educational purposes. Copying trades blindly without understanding them is a great way to learn expensive lessons.</p>
                  <div className="tnc-rule">
                    <span className="rule-icon">⚔</span>
                    <span>Be smarter than that.</span>
                  </div>
                </div>
              </div>

              <div className="tnc-section">
                <div className="tnc-num">04</div>
                <div className="tnc-content">
                  <h3>BTC Futures = High Risk</h3>
                  <p>This system operates on Bitcoin futures, which includes leverage and volatility.</p>
                  <p>If this type of trading conflicts with your personal values, religious or moral beliefs — simply don't use it. No hard feelings.</p>
                </div>
              </div>

              <div className="tnc-section">
                <div className="tnc-num">05</div>
                <div className="tnc-content">
                  <h3>No Liability (Yes, Really)</h3>
                  <p>You are fully responsible for your decisions, your trades, your profits, and your losses.</p>
                  <div className="tnc-rule">
                    <span className="rule-icon">◈</span>
                    <span>Nothing here is financial advice. Nothing here guarantees outcomes. If things go well — good for you. If things go badly — also on you.</span>
                  </div>
                </div>
              </div>

              <div className="tnc-section">
                <div className="tnc-num">06</div>
                <div className="tnc-content">
                  <h3>System Behavior</h3>
                  <p>Signals may have slight delays depending on system conditions. Markets move fast. Faster than you sometimes. Don't expect perfection.</p>
                </div>
              </div>

              <div className="tnc-section">
                <div className="tnc-num">07</div>
                <div className="tnc-content">
                  <h3>Access & Usage</h3>
                  <p>This platform is provided as a read-only and signal-based system. Execution is entirely up to you.</p>
                </div>
              </div>

              <div className="tnc-section">
                <div className="tnc-num">08</div>
                <div className="tnc-content">
                  <h3>Contact / Signals</h3>
                  <p>Questions, ideas, or complaints?</p>
                  <div className="tnc-links">
                    <a href="https://instagram.com/99qm" target="_blank" rel="noopener noreferrer" className="tnc-contact-link">
                      <span className="contact-icon">📸</span>
                      <span>Instagram: @99qm</span>
                    </a>
                    <a href="https://t.me/Leviurgentbot" target="_blank" rel="noopener noreferrer" className="tnc-contact-link">
                      <span className="contact-icon">✈</span>
                      <span>Real-time signals: @Leviurgentbot</span>
                    </a>
                  </div>
                </div>
              </div>

              <div className="tnc-final">
                <div className="final-divider">
                  <span>⚔</span>
                  <div className="fd-line" />
                  <span>FINAL NOTE</span>
                  <div className="fd-line" />
                  <span>⚔</span>
                </div>
                <p>If you've read all this and still want to proceed: <strong>Good.</strong></p>
                <p>Just remember — the market doesn't care about your feelings.</p>
                <p className="final-cta">Act accordingly.</p>
              </div>

              <div className="tnc-footer-actions">
                <button className="tnc-decline" onClick={() => setShowTnC(false)}>CLOSE</button>
                <button className="tnc-accept" onClick={() => { setAgreed(true); setShowTnC(false) }}>
                  I UNDERSTAND & ACCEPT
                </button>
              </div>

            </div>
          </div>
        </div>
      )}
    </div>
  )
}
