import './Footer.css'

export function Footer() {
  return (
    <footer className="otter-footer">
      <div className="otter-footer-inner">
        <div className="footer-brand">
          <span className="footer-logo">Otter</span>
          <p className="footer-tagline">Audio Transcription Service</p>
        </div>

        <div className="footer-links">
          <div className="footer-col">
            <h4>Product</h4>
            <a href="#product">Otter for individuals</a>
            <a href="#dashboard">Dashboard</a>
            <a href="#resources">Resources</a>
          </div>
          <div className="footer-col">
            <h4>Resources</h4>
            <a href="#resources">Blog</a>
            <a href="#resources">FAQ</a>
          </div>
          <div className="footer-col">
            <h4>Company</h4>
            <a href="#product">About</a>
          </div>
        </div>
      </div>

      <div className="footer-bottom">
        <p>© 2026 Audio Transcription Service · Powered by Otter-style UI</p>
        <div className="footer-legal">
          <a href="#product">Terms of service</a>
          <a href="#product">Privacy policy</a>
        </div>
      </div>
    </footer>
  )
}
