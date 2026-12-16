import { useEffect, useRef, useState } from 'react'
import { asset } from '../links'
import Wind from './Wind'
import { CAPTURES } from '../captures'

const DIALOG = { w: CAPTURES.settings.width, h: CAPTURES.settings.height }
const KEY_FIELD = CAPTURES.settings.key
const SAVE = CAPTURES.settings.save
const ASK = CAPTURES['bar-ask']

const pct = (v: number, of: number) => `${((v / of) * 100).toFixed(2)}%`

type Props = {
  /** Play the sequence when scrolled into view (otherwise show the end state). */
  play?: boolean
  label?: string
  id?: string
  /** Draw its own sky and wind; off when the page already sets it on the sky. */
  sky?: boolean
}

/**
 * OpenSky answering "Where do I paste my API key?" by pointing at its own
 * settings field: the bar arrives, the pointer lands, the field is circled,
 * the caption appears. Steps are CSS transitions on opacity and transform.
 */
export default function Replay({ play = true, label = 'Paste it here', id, sky = true }: Props) {
  const ref = useRef<HTMLDivElement>(null)
  const [step, setStep] = useState(4)
  const [runs, setRuns] = useState(0)

  useEffect(() => {
    if (!play) return
    const el = ref.current
    if (!el) return
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    let timers: number[] = []
    const run = () => {
      setStep(0)
      timers = [350, 1150, 1750, 2450].map((t, i) => window.setTimeout(() => setStep(i + 1), t))
    }
    const io = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          run()
          io.disconnect()
        }
      },
      { threshold: 0.35 },
    )
    if (runs === 0) io.observe(el)
    else run()
    return () => {
      io.disconnect()
      timers.forEach(window.clearTimeout)
    }
  }, [play, runs])

  return (
    <figure className={sky ? 'replay' : 'replay replay--bare'} data-kind="product" id={id}>
      <div className="replay__stage" ref={ref} data-step={step}>
        {sky && (
          <>
            <div className="replay__sky" data-slot="desktop" data-alt="A bright blue sky with wind-blown clouds, as a desktop wallpaper">
              <img
                src={asset('photos/sky-wind.jpg')}
                width={2000}
                height={1330}
                alt=""
                style={{ objectPosition: '50% 40%' }}
                fetchPriority="high"
              />
            </div>
            <Wind />
          </>
        )}

        <img
          className="replay__bar"
          data-motion
          src={asset('captures/bar-ask.png')}
          width={ASK.width}
          height={ASK.height}
          alt="The OpenSky bar with the question it heard: Where do I paste my API key?"
        />

        <div className="replay__dialog" style={{ aspectRatio: `${DIALOG.w} / ${DIALOG.h}` }}>
          <img
            src={asset('captures/settings.png')}
            width={DIALOG.w}
            height={DIALOG.h}
            alt="OpenSky settings with OpenAI picked: API key, model and Fetch models"
          />
          <span
            className="replay__ring"
            data-motion
            aria-hidden="true"
            style={{
              left: pct(KEY_FIELD.x - 6, DIALOG.w),
              top: pct(KEY_FIELD.y - 7, DIALOG.h),
              width: pct(KEY_FIELD.w + 12, DIALOG.w),
              height: pct(KEY_FIELD.h + 14, DIALOG.h),
            }}
          />
          <span
            className="replay__pointer"
            data-motion
            aria-hidden="true"
            style={{ left: pct(KEY_FIELD.x + 120, DIALOG.w), top: pct(KEY_FIELD.y + 4, DIALOG.h) }}
          >
            <svg viewBox="0 0 24 30" width="24" height="30">
              <path d="M12 30 2 4h20z" />
            </svg>
            <span className="replay__tag">{label}</span>
          </span>
          <span
            className="replay__pulse"
            data-motion
            aria-hidden="true"
            style={{ left: pct(SAVE.x + SAVE.w / 2, DIALOG.w), top: pct(SAVE.y + SAVE.h / 2, DIALOG.h) }}
          />
        </div>

        <p className="replay__caption" data-motion>
          Paste your key here, then press Save.
        </p>
        {play && (
          <button type="button" className="replay__again" onClick={() => setRuns((r) => r + 1)}>
            Play again
          </button>
        )}
      </div>
    </figure>
  )
}
