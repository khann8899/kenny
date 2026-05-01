import { useState, useEffect } from 'react'

const DIRECTIONS = [
  { value: 'both', label: 'BOTH', icon: '⇅' },
  { value: 'long_only', label: 'LONGS ONLY', icon: '▲' },
  { value: 'short_only', label: 'SHORTS ONLY', icon: '▼' },
]

const LEVERAGES = [1, 2, 3, 5, 7, 10, 15, 20, 25, 50, 75, 100]

export default function Controls({ data, send, connected, isAdmin }) {
  const state = data?.state
  const params = data?.strategy_params ?? {}
  const running = state?.running ?? false
  const leverage = state?.leverage ?? 5

  const [localParams, setLocalParams] = useState(params)
  const [saved, setSaved] = useState(false)

  useEffect(() => {
    if (data?.strategy_params) setLocalParams(p => ({ ...p, ...data.strategy_params }))
  }, [data?.strategy_params])

  const set = (key, val) => {
    if (!isAdmin) return
    setLocalParams(p => ({ ...p, [key]: val }))
  }

  const applyStrategy = () => {
    if (!isAdmin) return
    send({ command: 'update_strategy', params: localParams })
    setSaved(true)
    setTimeout(() => setSaved(false), 2000)
  }

  const setLeverage = (val) => {
    if (!isAdmin) return
    send({ command: 'set_leverage', value: val })
  }

  const riskUsd = (state?.binance_balance?.total ?? 0) * (localParams.risk_pct ?? 10) / 100 * leverage

  // Read-only banner for viewers
  const ReadOnlyBanner = () => !isAdmin ? (
    <div className="readonly-banner">
      <span className="ro-icon">◈</span>
      <span>READ-ONLY MODE — You are viewing as an Operative. Only Commanders can modify settings.</span>
    </div>
  ) : null

  return (
    <div className="controls-panel">
      <ReadOnlyBanner />

      {/* Start/Stop — admin only */}
      {isAdmin && (
        <div className="control-section">
          <div className="section-header">◈ BOT CONTROL</div>
          <button
            className={`main-btn ${running ? 'btn-stop' : 'btn-start'} ${!connected ? 'btn-off' : ''}`}
            onClick={() => connected && send({ command: running ? 'stop' : 'start' })}
            disabled={!connected}
          >
            <span className="btn-icon">{running ? '■' : '▶'}</span>
            <span>{!connected ? 'BACKEND OFFLINE' : running ? 'STOP KENNY' : 'DEPLOY KENNY'}</span>
          </button>
        </div>
      )}

      {/* Bot status for viewers */}
      {!isAdmin && (
        <div className="control-section">
          <div className="section-header">◈ BOT STATUS</div>
          <div className="status-row">
            <div className={`status-badge ${running ? 'badge-running' : 'badge-stopped'}`}>
              <span>{running ? '▶ RUNNING' : '■ STOPPED'}</span>
            </div>
          </div>
        </div>
      )}

      {/* Direction */}
      <div className="control-section">
        <div className="section-header">◈ TRADE DIRECTION</div>
        <div className={`direction-grid ${!isAdmin ? 'readonly' : ''}`}>
          {DIRECTIONS.map(d => (
            <button
              key={d.value}
              className={`dir-btn ${localParams.trade_direction === d.value ? 'dir-active' : ''}`}
              onClick={() => set('trade_direction', d.value)}
              disabled={!isAdmin}
            >
              <span className="dir-icon">{d.icon}</span>
              <span>{d.label}</span>
            </button>
          ))}
        </div>
      </div>

      {/* Leverage */}
      <div className="control-section">
        <div className="section-header">
          ◈ LEVERAGE
          <span className="section-val" style={{ color: leverage >= 20 ? '#8b2020' : leverage >= 10 ? '#c8a84b' : '#6b9a4a' }}>
            {leverage}x
          </span>
        </div>
        <div className={`leverage-grid ${!isAdmin ? 'readonly' : ''}`}>
          {LEVERAGES.map(lev => (
            <button
              key={lev}
              className={`lev-btn ${leverage === lev ? 'lev-active' : ''} ${lev >= 20 ? 'lev-danger' : ''}`}
              onClick={() => setLeverage(lev)}
              disabled={!isAdmin}
            >
              {lev}x
            </button>
          ))}
        </div>
        {leverage >= 20 && <div className="danger-warn">⚠ HIGH LEVERAGE — EXTREME LIQUIDATION RISK</div>}
      </div>

      {/* Risk */}
      <div className="control-section">
        <div className="section-header">
          ◈ RISK PER TRADE
          <span className="section-val" style={{ color: '#8b2020' }}>${riskUsd.toFixed(2)}</span>
        </div>
        <div className="risk-row">
          <input
            type="range" min={1} max={95} value={localParams.risk_pct ?? 10}
            className="risk-slider"
            onChange={e => set('risk_pct', parseFloat(e.target.value))}
            disabled={!isAdmin}
          />
          <span className="risk-pct">{localParams.risk_pct ?? 10}%</span>
        </div>
        <div className="risk-formula">
          Formula: balance × {localParams.risk_pct ?? 10}% × {leverage}x leverage = ${riskUsd.toFixed(2)} notional
        </div>
      </div>

      {/* Strategy params */}
      <div className="control-section">
        <div className="section-header">◈ STRATEGY PARAMETERS</div>
        <div className="params-grid">
          {[
            { key: 'ema_fast', label: 'EMA Fast', min: 5, max: 50 },
            { key: 'ema_slow', label: 'EMA Slow', min: 20, max: 200 },
            { key: 'rsi_overbought', label: 'RSI OB', min: 55, max: 95 },
            { key: 'rsi_oversold', label: 'RSI OS', min: 5, max: 45 },
            { key: 'volume_multiplier', label: 'Volume Min', min: 0.5, max: 3, step: 0.1 },
            { key: 'atr_sl_multiplier', label: 'ATR SL', min: 0.3, max: 5, step: 0.1 },
            { key: 'rr_ratio', label: 'R:R Ratio', min: 0.5, max: 10, step: 0.1 },
            { key: 'chop_threshold', label: 'Chop %', min: 0.05, max: 1, step: 0.05 },
          ].map(p => (
            <div key={p.key} className="param-item">
              <label className="param-label">{p.label}</label>
              <input
                type="number" className="param-input"
                min={p.min} max={p.max} step={p.step ?? 1}
                value={localParams[p.key] ?? ''}
                onChange={e => set(p.key, parseFloat(e.target.value))}
                disabled={!isAdmin}
              />
            </div>
          ))}
        </div>

        <div className="toggle-row">
          <span className="toggle-label">REQUIRE PULLBACK</span>
          <div
            className={`aot-toggle ${localParams.pullback_required ? 'tog-on' : 'tog-off'} ${!isAdmin ? 'tog-disabled' : ''}`}
            onClick={() => isAdmin && set('pullback_required', !localParams.pullback_required)}
          >
            <div className="tog-knob" />
          </div>
        </div>
      </div>

      {/* Apply — admin only */}
      {isAdmin && (
        <button className={`apply-btn ${saved ? 'apply-saved' : ''}`} onClick={applyStrategy}>
          {saved ? '✓ ORDERS CONFIRMED' : 'CONFIRM STRATEGY'}
        </button>
      )}
    </div>
  )
}
