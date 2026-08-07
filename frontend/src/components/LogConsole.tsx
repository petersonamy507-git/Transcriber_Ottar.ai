import { useEffect, useRef } from 'react'
import './LogConsole.css'

interface LogConsoleProps {
  logText: string
}

export function LogConsole({ logText }: LogConsoleProps) {
  const consoleRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const el = consoleRef.current
    if (el) {
      el.scrollTop = el.scrollHeight
    }
  }, [logText])

  const displayText = logText || '(No output yet)'

  return (
    <section className="log-section" aria-labelledby="output-heading">
      <h2 id="output-heading" className="log-section-title">
        Output
      </h2>
      <div
        ref={consoleRef}
        id="log-console"
        className="log-console"
        role="log"
        aria-live="polite"
        aria-relevant="additions"
      >
        <pre>{displayText}</pre>
      </div>
    </section>
  )
}
