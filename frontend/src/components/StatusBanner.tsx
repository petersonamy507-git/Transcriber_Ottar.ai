import './StatusBanner.css'

interface StatusBannerProps {
  running: boolean
}

export function StatusBanner({ running }: StatusBannerProps) {
  if (running) {
    return (
      <div className="status-banner status-running" role="status">
        <span className="status-indicator" aria-hidden="true" />
        🟢 Processing is running. Log updates below. Use sidebar to Stop.
      </div>
    )
  }

  return (
    <div className="status-banner status-idle" role="status">
      👆 Ensure backend is running, then click <strong>Start processing</strong> in the sidebar.
    </div>
  )
}
