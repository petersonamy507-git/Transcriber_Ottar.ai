import { IconChevronDown, IconImport, IconMic, IconSearch, IconStop, IconVideo } from './icons'
import './TopBar.css'

interface TopBarProps {
  running: boolean
  loading: boolean
  connected: boolean | null
  onRecord: () => void
  onStop: () => void
}

export function TopBar({ running, loading, connected, onRecord, onStop }: TopBarProps) {
  return (
    <header className="top-bar">
      <div className="search-box">
        <IconSearch />
        <input type="text" placeholder="Ask or search" readOnly />
        <kbd>Ctrl K</kbd>
      </div>

      <div className="top-bar-actions">
        <button type="button" className="icon-btn" aria-label="Video">
          <IconVideo />
        </button>

        <button type="button" className="text-btn">
          <IconImport />
          Import
        </button>

        {running ? (
          <button
            type="button"
            className="record-btn stop-btn"
            onClick={onStop}
            disabled={loading}
          >
            <IconStop />
            Stop
          </button>
        ) : (
          <button
            type="button"
            className="record-btn"
            onClick={onRecord}
            disabled={loading || connected === false}
            title={connected === false ? 'Start backend first' : 'Start processing'}
          >
            <IconMic />
            Record
          </button>
        )}
      </div>
    </header>
  )
}

export function FeedHeader() {
  const today = new Date().toLocaleDateString('en-US', {
    weekday: undefined,
    month: 'short',
    day: 'numeric',
  })

  return (
    <div className="feed-header">
      <button type="button" className="feed-date-btn">
        Today, {today}
        <IconChevronDown />
      </button>
      <button type="button" className="feed-filter-btn">
        For you
        <IconChevronDown />
      </button>
    </div>
  )
}
