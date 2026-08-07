import './TopBanner.css'

export function TopBanner() {
  return (
    <div className="top-banner">
      <span>
        Connect your Zoom account so Notetaker can join meetings you host.{' '}
        <a href="#learn">Learn more</a>
      </span>
      <button type="button" className="top-banner-btn">
        Connect
      </button>
    </div>
  )
}
