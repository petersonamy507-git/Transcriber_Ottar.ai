import './Header.css'

export function Header() {
  return (
    <header className="otter-header">
      <div className="otter-header-inner">
        <a href="/" className="otter-logo">
          <span className="otter-logo-icon" aria-hidden="true">
            <svg viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg">
              <circle cx="16" cy="16" r="15" fill="#0066FF" />
              <ellipse cx="11" cy="13" rx="2.5" ry="3" fill="white" />
              <ellipse cx="21" cy="13" rx="2.5" ry="3" fill="white" />
              <circle cx="11" cy="13" r="1.2" fill="#1a1a2e" />
              <circle cx="21" cy="13" r="1.2" fill="#1a1a2e" />
              <ellipse cx="16" cy="19" rx="4" ry="2.5" fill="white" />
              <circle cx="16" cy="18" r="1" fill="#1a1a2e" />
            </svg>
          </span>
          <span className="otter-logo-text">Otter</span>
        </a>

        <nav className="otter-nav" aria-label="Main navigation">
          <a href="#product">Product</a>
          <a href="#resources">Resources</a>
          <a href="#dashboard">Dashboard</a>
        </nav>

        <div className="otter-header-actions">
          <button type="button" className="btn-text">
            Sign in
          </button>
          <button type="button" className="btn-primary-sm">
            Start for free
          </button>
        </div>
      </div>
    </header>
  )
}
