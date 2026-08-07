import { useEffect, useMemo, useRef } from 'react'
import { MeetingCard, type MeetingItem } from './MeetingCard'
import { FeedHeader } from './TopBar'
import './MeetingCard.css'

const SAMPLE_MEETINGS: MeetingItem[] = [
  {
    id: '1',
    initial: 'S',
    avatarColor: '#6366f1',
    title: "Pluto's Crawfish LLC and Syed Ijlal",
    time: '9:02 PM',
    duration: '28 min',
    owner: 'Syed Ijlal (You)',
    summary:
      'The meeting began with Syed Ijlal from Inovio Tech introducing himself and the company, which provides IT support and managed services. The customer, representing Pluto\'s Crawfish LLC, expressed interest in IT support for their restaurant business, including POS systems and network infrastructure. Syed offered a free assessment and discussed pricing options for managed services.',
    comments: 7,
  },
  {
    id: '2',
    initial: 'S',
    avatarColor: '#8b5cf6',
    title: 'Syed Ijlal and Syed Ijlal',
    time: '8:45 PM',
    duration: '15 min',
    owner: 'Syed Ijlal (You)',
    summary:
      'Internal team sync covering transcription pipeline status, voice file processing workflow, and DocFiles output review. Discussed WhisperX alignment accuracy and OpenAI summary generation for customer call recordings.',
    comments: 3,
  },
  {
    id: '3',
    initial: 'S',
    avatarColor: '#ec4899',
    title: 'Syed Ijlal and Syed Ijlal',
    time: '7:30 PM',
    duration: '22 min',
    owner: 'Syed Ijlal (You)',
    summary:
      'Review of AWS voice sync configuration and s_voice.py hourly download schedule. Confirmed voices folder monitoring and automatic cleanup of processed audio files after transcription completion.',
    comments: 5,
  },
]

const YESTERDAY_MEETINGS: MeetingItem[] = [
  {
    id: '4',
    initial: 'S',
    avatarColor: '#14b8a6',
    title: 'Syed Ijlal and Syed Ijlal',
    time: '6:15 PM',
    duration: '18 min',
    owner: 'Syed Ijlal (You)',
    summary:
      'Follow-up on keyword detection results from customer support calls. Reviewed flagged terms including refund requests, escalation mentions, and support-required indicators in processed transcripts.',
    comments: 2,
  },
  {
    id: '5',
    initial: 'S',
    avatarColor: '#f59e0b',
    title: 'Syed Ijlal and Syed Ijlal',
    time: '3:40 PM',
    duration: '31 min',
    owner: 'Syed Ijlal (You)',
    summary:
      'Configuration walkthrough for main5.py processing pipeline including MP3 conversion, 25-second chunk transcription, and unified conversation output generation with final consolidated summaries.',
    comments: 4,
  },
]

interface FeedPanelProps {
  running: boolean
  logText: string
  error: string | null
}

function parseCompletedFromLog(logText: string): MeetingItem[] {
  const lines = logText.split('\n')
  const items: MeetingItem[] = []

  for (const line of lines) {
    const match = line.match(/Completed processing:\s*(.+)/i)
    if (match) {
      const filename = match[1].trim()
      const name = filename.replace(/\.[^.]+$/, '')
      items.push({
        id: `log-${name}`,
        initial: name.charAt(0).toUpperCase(),
        avatarColor: '#0057ff',
        title: name,
        time: 'Just now',
        duration: 'Processing complete',
        owner: 'Audio Transcription',
        summary: `Transcription completed for ${filename}. Output saved to DocFiles folder.`,
        comments: 1,
      })
    }
  }

  return items.reverse()
}

export function FeedPanel({ running, logText, error }: FeedPanelProps) {
  const logRef = useRef<HTMLDivElement>(null)
  const completedMeetings = useMemo(() => parseCompletedFromLog(logText), [logText])
  const displayLog = logText || '(No output yet)'

  useEffect(() => {
    if (logRef.current) {
      logRef.current.scrollTop = logRef.current.scrollHeight
    }
  }, [logText, running])

  const yesterday = new Date()
  yesterday.setDate(yesterday.getDate() - 1)
  const yesterdayLabel = yesterday.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
  })

  return (
    <div className="feed-panel">
      <FeedHeader />

      <div className="feed-content">
        {error && <div className="error-toast" role="alert">{error}</div>}

        {running && (
          <div className="processing-panel">
            <div className="processing-panel-header">
              <span className="processing-dot" />
              Processing audio from voices folder — log updates live
            </div>
            <div ref={logRef} className="processing-log" role="log" aria-live="polite">
              <pre>{displayLog}</pre>
            </div>
          </div>
        )}

        {completedMeetings.map((meeting) => (
          <MeetingCard key={meeting.id} meeting={meeting} />
        ))}

        {SAMPLE_MEETINGS.map((meeting) => (
          <MeetingCard key={meeting.id} meeting={meeting} />
        ))}

        <h3 className="date-divider">Yesterday, {yesterdayLabel}</h3>

        {YESTERDAY_MEETINGS.map((meeting) => (
          <MeetingCard key={meeting.id} meeting={meeting} />
        ))}
      </div>
    </div>
  )
}
