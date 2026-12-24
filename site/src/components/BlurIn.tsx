import { motion, MotionConfig } from 'motion/react'

const FROM = { filter: 'blur(8px)', opacity: 0.35, y: 8 }
const TO = { filter: 'blur(0px)', opacity: 1, y: 0 }

/** The page's heading, which comes into focus word by word. data-motion keeps it readable without JavaScript. */
export default function BlurIn({ text, className }: { text: string; className: string }) {
  const words = text.split(' ')
  return (
    <MotionConfig reducedMotion="user">
      <h1 className={className} style={{ display: 'flex', flexWrap: 'wrap' }}>
        <span className="visually-hidden">{text}</span>
        {words.map((word, i) => (
          <motion.span
            key={i}
            data-motion
            aria-hidden="true"
            style={{ willChange: 'transform, filter, opacity' }}
            initial={FROM}
            animate={TO}
            transition={{ duration: 0.5, delay: i * 0.06, ease: [0.16, 1, 0.3, 1] }}
          >
            {i < words.length - 1 ? `${word}\u00A0` : word}
          </motion.span>
        ))}
      </h1>
    </MotionConfig>
  )
}
