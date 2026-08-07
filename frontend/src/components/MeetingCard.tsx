import { IconDocument } from './icons'
import './MeetingCard.css'

export interface MeetingItem {
  id: string
  initial: string
  avatarColor: string
  title: string
  time: string
  duration: string
  owner: string
  summary: string
  comments: number
}

interface MeetingCardProps {
  meeting: MeetingItem
}

export function MeetingCard({ meeting }: MeetingCardProps) {
  return (
    <article className="meeting-card">
      <div className="meeting-card-header">
        <span
          className="meeting-avatar"
          style={{ background: meeting.avatarColor }}
        >
          {meeting.initial}
        </span>
        <div className="meeting-meta">
          <h3 className="meeting-title">{meeting.title}</h3>
          <p className="meeting-details">
            {meeting.time} · {meeting.duration} · {meeting.owner}
          </p>
        </div>
      </div>

      <p className="meeting-summary">
        {meeting.summary}
        <button type="button" className="show-more">Show more</button>
      </p>

      <div className="meeting-footer">
        <span className="meeting-comments">
          <IconDocument />
          {meeting.comments}
        </span>
      </div>
    </article>
  )
}
