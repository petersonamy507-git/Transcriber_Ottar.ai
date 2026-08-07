import {
  IconChat,
  IconChevronDown,
  IconDesktop,
  IconExplore,
  IconFolder,
  IconHome,
  IconIntegrations,
  IconPlus,
  OtterLogo,
} from './icons'
import './Sidebar.css'

interface SidebarProps {
  connected: boolean | null
  running: boolean
}

export function Sidebar({ connected, running }: SidebarProps) {
  return (
    <aside className="sidebar">
      <div className="sidebar-logo">
        <OtterLogo />
      </div>

      <div className="sidebar-profile">
        <button type="button" className="profile-btn">
          <span className="profile-avatar">SI</span>
          <span className="profile-info">
            <span className="profile-name">Syed Ijlal</span>
            <span className="profile-email">syedijlal@inov.io</span>
          </span>
          <IconChevronDown />
        </button>
        <button type="button" className="invite-btn">
          <IconPlus />
          Invite Teammates
        </button>
      </div>

      <nav className="sidebar-nav">
        <a href="#home" className="nav-item active">
          <IconHome />
          Home
        </a>
        <a href="#chat" className="nav-item">
          <IconChat />
          AI Chat
        </a>
        <a href="#explore" className="nav-item">
          <IconExplore />
          Explore
        </a>
        <a href="#integrations" className="nav-item">
          <IconIntegrations />
          Integrations
        </a>
      </nav>

      <div className="sidebar-section">
        <button type="button" className="section-header">
          <span>CHANNELS</span>
          <IconChevronDown />
        </button>
        <a href="#general" className="section-item">
          <span className="channel-hash">#</span> General
        </a>
      </div>

      <div className="sidebar-section">
        <button type="button" className="section-header">
          <span>DIRECT MESSAGES</span>
          <IconChevronDown />
        </button>
      </div>

      <div className="sidebar-section">
        <button type="button" className="section-header">
          <span>FOLDERS</span>
          <IconChevronDown />
        </button>
        <a href="#abidan" className="section-item">
          <IconFolder /> Abidan
        </a>
        <a href="#eddie" className="section-item">
          <IconFolder /> Eddie
        </a>
        <a href="#sajjad" className="section-item">
          <IconFolder /> SAJJAD
        </a>
      </div>

      <div className="sidebar-spacer" />

      <div className="sidebar-bottom">
        <div className="backend-status">
          {connected === null && <span className="status-dot checking" />}
          {connected === true && <span className="status-dot connected" title="Backend connected" />}
          {connected === false && <span className="status-dot disconnected" title="Backend offline" />}
          <span className="backend-status-text">
            {connected === null && 'Checking backend...'}
            {connected === true && (running ? 'Processing active' : 'Backend connected')}
            {connected === false && 'Backend offline'}
          </span>
        </div>

        <button type="button" className="desktop-app-btn">
          <IconDesktop />
          Get the desktop app
        </button>

        <div className="upgrade-card">
          <p className="upgrade-title">Business</p>
          <p className="upgrade-desc">
            Get Otter Meeting Agent for your team. Contact Sales to learn more.
          </p>
          <button type="button" className="upgrade-btn">
            Contact Sales
          </button>
        </div>
      </div>
    </aside>
  )
}
