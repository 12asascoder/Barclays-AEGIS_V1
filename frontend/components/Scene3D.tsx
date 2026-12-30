'use client'

import { MutableRefObject, useEffect, useRef, useState } from 'react'
import type { SceneState } from '@/lib/scenes'

type Props = {
  kind: 'shield' | 'network'
  label: string
  dark?: boolean
  explode?: number
  /** Written on scroll by the parent, read every frame, so scrolling never re-renders React. */
  stateRef?: MutableRefObject<SceneState>
  className?: string
}

export default function Scene3D({ kind, label, dark = false, explode = 0, stateRef, className }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const own = useRef<SceneState>({ explode, active: -1, dark })
  const state = stateRef ?? own
  const [failed, setFailed] = useState(false)
  state.current.dark = dark

  useEffect(() => {
    let stop: (() => void) | undefined
    let gone = false
    import('@/lib/scenes')
      .then(({ mountScene }) => { if (!gone && canvas.current) stop = mountScene(canvas.current, kind, state.current) })
      .catch(() => setFailed(true)) // no WebGL: show the flat mark instead
    return () => { gone = true; stop?.() }
  }, [kind, state])

  if (failed) {
    return (
      <div className={className} role="img" aria-label={label} style={{ display: 'grid', placeItems: 'center' }}>
        <svg viewBox="0 0 28 32" width="35%" aria-hidden><path d="M14 1c4 3 8 4 12 4 1 12-3 21-12 26C5 26 1 17 2 5c4 0 8-1 12-4Z" fill="#0071e3" /><path d="m9 15 4 4 7-8" fill="none" stroke="#fff" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" /></svg>
      </div>
    )
  }
  return <canvas ref={canvas} className={className} role="img" aria-label={label} tabIndex={kind === 'network' ? 0 : undefined} />
}
