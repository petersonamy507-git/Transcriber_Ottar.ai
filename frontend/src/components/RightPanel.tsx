import { useState } from 'react'
import {
  IconAt,
  IconChevronDown,
  IconEdit,
  IconExpand,
  IconPlus,
  IconSend,
} from './icons'
import './RightPanel.css'

interface RightPanelProps {
  running: boolean
  logText: string
}

type Tab = 'chat' | 'meetings' | 'actions'

export function RightPanel({ running, logText }: RightPanelProps) {
  const [activeTab, setActiveTab] = useState<Tab>('chat')
  const [chatInput, setChatInput] = useState('')
  const [dismissedPrivacy, setDismissedPrivacy] = useState(false)

  return (
    <aside className="right-panel">
      <div className="right-tabs">
        <button
          type="button"
          className={`right-tab ${activeTab === 'chat' ? 'active' : ''}`}
          onClick={() => setActiveTab('chat')}
        >
          AI Chat
        </button>
        <button
          type="button"
          className={`right-tab ${activeTab === 'meetings' ? 'active' : ''}`}
          onClick={() => setActiveTab('meetings')}
        >
          Meetings
          {running && <span className="tab-badge live" />}
        </button>
        <button
          type="button"
          className={`right-tab ${activeTab === 'actions' ? 'active' : ''}`}
          onClick={() => setActiveTab('actions')}
        >
          Action Items
          <span className="tab-count">(43)</span>
        </button>
      </div>

      <div className="right-panel-toolbar">
        <button type="button" className="new-chat-btn">
          New chat
          <IconChevronDown />
        </button>
        <div className="toolbar-actions">
          <button type="button" className="toolbar-icon-btn" aria-label="Edit">
            <IconEdit />
          </button>
          <button type="button" className="toolbar-icon-btn" aria-label="Expand">
            <IconExpand />
          </button>
        </div>
      </div>

      <div className="right-panel-body">
        {activeTab === 'chat' && (
          <div className="chat-empty">
            <p className="chat-empty-title">Ask anything about your conversations</p>
            <p className="chat-empty-desc">
              Get answers, summaries, and insights from your meeting transcripts.
            </p>
          </div>
        )}

        {activeTab === 'meetings' && (
          <div className="meetings-log-view">
            {running ? (
              <>
                <div className="live-indicator">
                  <span className="live-dot" />
                  Live processing output
                </div>
                <div className="meetings-log">
                  <pre>{logText || '(Waiting for output...)'}</pre>
                </div>
              </>
            ) : (
              <div className="meetings-idle">
                <p>No active processing session.</p>
                <p className="meetings-idle-hint">
                  Click <strong>Record</strong> in the top bar to start transcribing audio from the voices folder.
                </p>
              </div>
            )}
          </div>
        )}

        {activeTab === 'actions' && (
          <div className="actions-list">
            {[
              'Follow up on refund request — Pluto\'s Crawfish LLC',
              'Schedule IT assessment for restaurant POS',
              'Review keyword flags in latest transcript',
              'Sync new voice files from AWS',
            ].map((item) => (
              <label key={item} className="action-item">
                <input type="checkbox" />
                <span>{item}</span>
              </label>
            ))}
          </div>
        )}
      </div>

      {activeTab === 'chat' && (
        <div className="chat-composer">
          {!dismissedPrivacy && (
            <div className="privacy-notice">
              <span>Your chat is always private.</span>
              <button type="button" onClick={() => setDismissedPrivacy(true)}>
                Got it
              </button>
            </div>
          )}

          <div className="composer-box">
            <button type="button" className="add-context-btn">
              <IconAt /> Add context
            </button>
            <textarea
              value={chatInput}
              onChange={(e) => setChatInput(e.target.value)}
              placeholder="Ask anything about your conversations"
              rows={3}
            />
            <div className="composer-footer">
              <button type="button" className="composer-plus" aria-label="Add">
                <IconPlus />
              </button>
              <button type="button" className="composer-advanced">
                Advanced
              </button>
              <button
                type="button"
                className="composer-send"
                disabled={!chatInput.trim()}
                aria-label="Send"
              >
                <IconSend />
              </button>
            </div>
          </div>
        </div>
      )}
    </aside>
  )
}
