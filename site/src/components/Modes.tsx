import { useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { asset } from '../links'
import FadeContent from './reactbits/FadeContent'
import { CAPTURES } from '../captures'

type Mode = {
  id: string
  tab: string
  line: string
  shots: { img: string; w: number; h: number; alt: string }[]
  mark?: { x: number; y: number; w: number; h: number }
}

const { 'bar-running': RUNNING, 'bar-done': DONE, 'bar-review': REVIEW, settings: SETTINGS } = CAPTURES

const MODES: Mode[] = [
  {
    id: 'do',
    tab: 'Do it',
    line: 'Ask for a result. OpenSky clicks and types until it is done, and you watch every move.',
    shots: [
      { img: 'captures/bar-running.png', w: RUNNING.width, h: RUNNING.height, alt: 'The OpenSky pill while it works: Opening Wi-Fi settings, with a Stop button.' },
      { img: 'captures/bar-done.png', w: DONE.width, h: DONE.height, alt: "The OpenSky bar when finished: Done. Wi-Fi settings are open and you're connected to Home-5G." },
    ],
  },
  {
    id: 'show',
    tab: 'Show me',
    line: 'Ask how. It points, circles and captions on your screen, and leaves the clicking to you.',
    shots: [{ img: 'captures/settings.png', w: SETTINGS.width, h: SETTINGS.height, alt: 'The OpenSky settings window, with the Fetch models button circled.' }],
    mark: SETTINGS.fetch,
  },
  {
    id: 'ask',
    tab: 'Ask me first',
    line: 'Sending, buying or deleting? It stops and waits for you to press Allow.',
    shots: [{ img: 'captures/bar-review.png', w: REVIEW.width, h: REVIEW.height, alt: 'The OpenSky bar asking before it presses Send on an email to Alex, with Allow and Deny.' }],
  },
]

const pct = (v: number, of: number) => `${((v / of) * 100).toFixed(2)}%`

export default function Modes({ head }: { head: ReactNode }) {
  const [active, setActive] = useState(0)
  const tabs = useRef<(HTMLButtonElement | null)[]>([])

  const onKey = (e: KeyboardEvent) => {
    const step = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0
    if (!step) return
    e.preventDefault()
    const next = (active + step + MODES.length) % MODES.length
    setActive(next)
    tabs.current[next]?.focus()
  }

  return (
    <div className="split modes">
      <div className="split__head">
      {head}
      <div className="modes__tabs" role="tablist" aria-label="How OpenSky helps" onKeyDown={onKey}>
        {MODES.map((m, i) => (
          <button
            key={m.id}
            ref={(el) => { tabs.current[i] = el }}
            className="modes__tab"
            role="tab"
            id={`tab-${m.id}`}
            aria-selected={i === active}
            aria-controls={`panel-${m.id}`}
            tabIndex={i === active ? 0 : -1}
            onClick={() => setActive(i)}
          >
            {m.tab}
          </button>
        ))}
      </div>
      </div>
      <div className="split__body">
      {MODES.map((m, i) => (
        <div
          key={m.id}
          className="modes__panel"
          role="tabpanel"
          id={`panel-${m.id}`}
          aria-labelledby={`tab-${m.id}`}
          hidden={i !== active}
        >
          <FadeContent key={i === active ? 'on' : 'off'} trigger="mount" duration={0.5} ease="power2.out" initialOpacity={0.2}>
          <p className="modes__line">{m.line}</p>
          <figure className="modes__shot" data-kind="product">
            <div className="modes__sky" data-slot="modes-sky" data-alt="Blue sky with wind-blown clouds">
              <img src={asset('photos/sky-wind.jpg')} width={2000} height={1330} alt="" loading="lazy" />
            </div>
            {m.shots.map((shot) => (
              <div key={shot.img} className="modes__frame" style={{ maxWidth: Math.min(shot.w, 600) }}>
                <img src={asset(shot.img)} width={shot.w} height={shot.h} alt={shot.alt} loading="lazy" />
                {m.mark && (
                  <span
                    className="modes__mark"
                    aria-hidden="true"
                    style={{
                      left: pct(m.mark.x - 4, shot.w),
                      top: pct(m.mark.y - 4, shot.h),
                      width: pct(m.mark.w + 8, shot.w),
                      height: pct(m.mark.h + 8, shot.h),
                    }}
                  />
                )}
              </div>
            ))}
          </figure>
          </FadeContent>
        </div>
      ))}
      </div>
    </div>
  )
}
