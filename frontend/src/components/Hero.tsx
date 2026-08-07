import './Hero.css'

export function Hero() {
  return (
    <section className="otter-hero" id="product">
      <div className="otter-hero-inner">
        <div className="otter-hero-content">
          <p className="otter-hero-eyebrow">Audio Transcription Service</p>
          <h1 className="otter-hero-title">
            Remember, search, and share your voice conversations
          </h1>
          <p className="otter-hero-subtitle">
            Otter is a smart note-taking app that empowers you to remember, search, and
            share your voice conversations. The <code>voices</code> folder holds the audio
            files to transcribe — start processing below to turn them into searchable
            transcripts.
          </p>
        </div>

        <div className="otter-hero-visual" aria-hidden="true">
          <div className="hero-card hero-card-main">
            <div className="hero-card-header">
              <span className="hero-dot green" />
              <span>Live transcription</span>
            </div>
            <div className="hero-transcript">
              <p><strong>Person 1:</strong> Welcome to the meeting...</p>
              <p><strong>Person 2:</strong> Thanks for joining today.</p>
              <p className="hero-transcript-active">
                <strong>Person 1:</strong> Let&apos;s review the audio files...
              </p>
            </div>
          </div>
          <div className="hero-card hero-card-side">
            <div className="hero-waveform">
              {[...Array(24)].map((_, i) => (
                <span key={i} style={{ height: `${20 + Math.sin(i * 0.8) * 18 + 10}px` }} />
              ))}
            </div>
            <p className="hero-card-label">Processing audio...</p>
          </div>
        </div>
      </div>
    </section>
  )
}
