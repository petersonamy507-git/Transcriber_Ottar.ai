import './ControlPanel.css'

interface ControlPanelProps {
  connected: boolean | null
  running: boolean
  loading: boolean
  actionMessage: string | null
  onStart: () => void
  onStop: () => void
}

export function ControlPanel({
  connected,
  running,
  loading,
  actionMessage,
  onStart,
  onStop,
}: ControlPanelProps) {
  return (
    <aside className="control-panel" aria-label="Processing controls">
      <div className="control-panel-section">
        <h2 className="control-panel-title">Backend</h2>
        <div className="backend-info">
          <p><strong>Backend Info:</strong></p>
          <ul>
            <li>Successfully connected to the backend.</li>
            <li>Backend runs until you click <strong>Stop</strong>.</li>
          </ul>
        </div>

        <div className="connection-status">
          {connected === null && (
            <span className="status-badge status-checking">Checking connection...</span>
          )}
          {connected === true && (
            <span className="status-badge status-connected">✅ Backend connected</span>
          )}
          {connected === false && (
            <span className="status-badge status-disconnected">
              ⚠️ Backend not reachable. Start it with:{' '}
              <code>uvicorn backend:app --host 0.0.0.0 --port 8000</code>
            </span>
          )}
        </div>
      </div>

      <hr className="control-divider" />

      <div className="control-panel-section">
        <h2 className="control-panel-title">Controls</h2>

        <button
          type="button"
          className="btn-start"
          onClick={onStart}
          disabled={loading || running}
        >
          ▶️ Start processing
        </button>

        <button
          type="button"
          className="btn-stop"
          onClick={onStop}
          disabled={loading}
        >
          ⏹️ Stop processing
        </button>

        {actionMessage && (
          <p className="action-message" role="status">
            {actionMessage}
          </p>
        )}
      </div>

      <hr className="control-divider" />

      <div className="control-panel-section">
        <h3 className="control-panel-subtitle">Info</h3>
        <ul className="info-list">
          <li><strong>voices:</strong> audio to transcribe</li>
          <li><strong>DocFiles:</strong> output transcripts</li>
        </ul>
      </div>
    </aside>
  )
}
