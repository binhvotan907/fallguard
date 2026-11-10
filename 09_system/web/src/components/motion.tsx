import { animate, motion, useInView, useMotionValue, useReducedMotion, useTransform, type Variants } from 'motion/react'
import { useEffect, useRef, type ReactNode } from 'react'
import { getLang } from '../i18n'

export const EASE = [0.22, 0.8, 0.24, 1] as const

const container: Variants = { hidden: {}, show: { transition: { staggerChildren: 0.05, delayChildren: 0.02 } } }
const item: Variants = {
  hidden: { opacity: 0, y: 12, scale: 0.985 },
  show: { opacity: 1, y: 0, scale: 1, transition: { duration: 0.45, ease: EASE } },
}

/** Khối có các phần tử con hiện dần lần lượt. */
export function Stagger({ children, className, style }: { children: ReactNode; className?: string; style?: React.CSSProperties }) {
  return <motion.div className={className} style={style} variants={container} initial="hidden" animate="show">{children}</motion.div>
}

export function StaggerItem({ children, className, style }: { children: ReactNode; className?: string; style?: React.CSSProperties }) {
  return <motion.div className={className} style={style} variants={item}>{children}</motion.div>
}

export function FadeIn({ children, delay = 0, y = 10, className }: { children: ReactNode; delay?: number; y?: number; className?: string }) {
  return (
    <motion.div className={className} initial={{ opacity: 0, y }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.45, delay, ease: EASE }}>
      {children}
    </motion.div>
  )
}

/** Số chạy mượt (spring) tới giá trị mới, chỉ chạy khi hiện trên màn hình. */
export function AnimatedNumber({ value, decimals = 0 }: { value: number; decimals?: number }) {
  const ref = useRef<HTMLSpanElement>(null)
  const inView = useInView(ref, { once: true })
  const reduce = useReducedMotion()
  const mv = useMotionValue(0)
  const text = useTransform(mv, (v) => v.toLocaleString(getLang() === 'en' ? 'en-US' : 'vi-VN', { minimumFractionDigits: decimals, maximumFractionDigits: decimals }))
  useEffect(() => {
    if (!inView) return
    if (reduce) { mv.set(value); return }
    const c = animate(mv, value, { duration: 0.9, ease: EASE })
    return () => c.stop()
  }, [value, inView, reduce, mv])
  return <motion.span ref={ref}>{text}</motion.span>
}

/** Khung xám nhấp nháy khi đang tải. */
export function Shimmer({ h = 14, w = '100%', r = 6, style }: { h?: number; w?: number | string; r?: number; style?: React.CSSProperties }) {
  return <span className="shimmer" style={{ height: h, width: w, borderRadius: r, ...style }} />
}
