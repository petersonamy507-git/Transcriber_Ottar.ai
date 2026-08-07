import { TopBanner } from './components/TopBanner'
import { Sidebar } from './components/Sidebar'
import { TopBar } from './components/TopBar'
import { FeedPanel } from './components/FeedPanel'
import { RightPanel } from './components/RightPanel'
import { useBackend } from './hooks/useBackend'
import './App.css'
import './components/FeedPanel.css'

function App() {
  const {
    connected,
    running,
    logText,
    error,
    loading,
    handleStart,
    handleStop,
  } = useBackend()

  return (
    <div className="app">
      <TopBanner />

      <div className="app-shell">
        <Sidebar connected={connected} running={running} />

        <div className="main-column">
          <TopBar
            running={running}
            loading={loading}
            connected={connected}
            onRecord={handleStart}
            onStop={handleStop}
          />
          <FeedPanel running={running} logText={logText} error={error} />
        </div>

        <RightPanel running={running} logText={logText} />
      </div>
    </div>
  )
}

export default App
