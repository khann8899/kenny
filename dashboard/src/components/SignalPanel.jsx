export default function SignalPanel({ data }) {
  const signal = data?.state?.last_signal
  const conditions = signal?.conditions ?? {}

  const indicators = signal ? [
    { label: 'EMA21', value: signal.ema21?.toFixed(2), color: '#c8a84b' },
    { label: 'EMA55', value: signal.ema55?.toFixed(2), color: '#8b6914' },
    { label: 'RSI', value: signal.rsi?.toFixed(1), color: signal.rsi > 70 ? '#8b2020' : signal.rsi < 30 ? '#c8a84b' : '#6b7a5a' },
    { label: 'ATR', value: signal.atr?.toFixed(0), color: '#6b7a5a' },
    { label: 'VOLUME', value: `${signal.volume_ratio?.toFixed(2)}x`, color: signal.volume_ratio >= 1.1 ? '#c8a84b' : '#8b2020' },
  ] : []

  return (
    <div className="signal-panel">
      {/* Indicators row */}
      <div className="indicators-grid">
        {indicators.map(ind => (
          <div key={ind.label} className="indicator-card">
            <div className="ind-label">{ind.label}</div>
            <div className="ind-value" style={{ color: ind.color }}>{ind.value ?? '—'}</div>
          </div>
        ))}
      </div>

      {/* Conditions */}
      <div className="conditions-panel">
        <div className="conditions-header">
          <span className="ch-icon">◈</span>
          <span>SIGNAL CONDITIONS</span>
          <div className="ch-line" />
        </div>
        <div className="conditions-grid">
          {Object.entries(conditions).map(([key, val]) => (
            <div key={key} className={`condition-item ${val ? 'cond-pass' : 'cond-fail'}`}>
              <div className="cond-indicator">
                <div className={`cond-dot ${val ? 'dot-pass' : 'dot-fail'}`} />
                <div className="cond-pulse" style={{ animationPlayState: val ? 'running' : 'paused' }} />
              </div>
              <span className="cond-name">{key.replace(/_/g, ' ').toUpperCase()}</span>
              <span className={`cond-status ${val ? 'status-pass' : 'status-fail'}`}>
                {val ? '✓ CLEAR' : '✗ BLOCK'}
              </span>
            </div>
          ))}
        </div>
      </div>

      {/* Status message */}
      {signal?.reason && (
        <div className="status-panel">
          <span className="sp-icon">⚡</span>
          <span className="sp-text">{signal.reason}</span>
        </div>
      )}
    </div>
  )
}
