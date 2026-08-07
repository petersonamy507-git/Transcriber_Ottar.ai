import './FeatureSection.css'

const features = [
  {
    title: 'Where conversations live',
    description:
      'Record and review in real time. Search, play, edit, organize, and share your conversations from any device.',
    icon: '🎙️',
  },
  {
    title: 'Smart transcription',
    description:
      'Magically turn voice into sharable, smart notes that sync audio, text, and speaker identification.',
    icon: '📝',
  },
  {
    title: 'Continuous monitoring',
    description:
      'Automatically processes new audio files from the voices folder and saves transcripts to DocFiles.',
    icon: '🔄',
  },
  {
    title: 'AI-powered summaries',
    description:
      'Generates structured dialogue, chunk summaries, and a final consolidated summary for every recording.',
    icon: '✨',
  },
]

export function FeatureSection() {
  return (
    <section className="feature-section" id="resources">
      <div className="feature-section-inner">
        <h2 className="feature-section-heading">Where conversations live</h2>
        <p className="feature-section-subheading">
          Record and review in real time. Search, play, edit, organize, and share your
          conversations from any device. Magically turn voice into sharable, smart notes
          that sync audio, text, and images.
        </p>

        <div className="feature-bento">
          {features.map((feature) => (
            <article key={feature.title} className="feature-card">
              <span className="feature-icon" aria-hidden="true">
                {feature.icon}
              </span>
              <h3>{feature.title}</h3>
              <p>{feature.description}</p>
            </article>
          ))}
        </div>
      </div>
    </section>
  )
}
