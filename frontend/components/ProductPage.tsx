'use client'

import { useEffect, useMemo, useRef, useState } from 'react'
import Link from 'next/link'
import { Moon, Sun } from 'lucide-react'
import Scene3D from './Scene3D'
import { review } from '@/lib/review'
import type { SceneState } from '@/lib/scenes'
import css from './ProductPage.module.css'

const REPO = 'https://github.com/12asascoder/Barclays-AEGIS_V1'

// On GitHub Pages there is no app to sign in to, so those links go to the setup guide.
const HOSTED = !process.env.NEXT_PUBLIC_STATIC
const APP = HOSTED ? '/login' : `${REPO}#run-it`

const LAYERS = [
  { name: 'Transactions', text: 'Every payment on the customer’s accounts is read in full, so the report starts from the record and not from memory.' },
  { name: 'Detection', text: 'AEGIS’s own model and seven rules look for structuring, layering, round trips, funnel accounts, sudden bursts, income that doesn’t match and listed countries.' },
  { name: 'Narrative', text: 'AEGIS writes the first draft and cites the transactions it relied on, so an analyst can trace each claim.' },
  { name: 'Quality', text: 'Evidence, traceability, completeness and the strength of the findings are measured on every draft, and added up to one score.' },
  { name: 'Review', text: 'The draft faces six checks on wording and detail. You see the gaps while there’s still time to close them.' },
]

const STATEMENT = 'A suspicious activity report gets one chance to make its case. AEGIS finds the weak spots first, so the people who read it find the evidence.'

const DRAFT = 'Several cash deposits were made at two branches in January.'
const PARTS = [
  { name: 'Who it’s about', text: 'The subject is Harbour Lane Trading, a customer and the account holder, registered as a single legal entity.' },
  { name: 'What’s suspicious', text: 'The activity is unusual. Its pattern is a red flag and a known indicator of structuring, which makes it suspicious.' },
  { name: 'The transactions', text: 'Transaction txn_id 4471 was a payment in the amount of 9,400. Transaction txn_id 4472 was a payment in the amount of 9,350.' },
  { name: 'When it happened', text: 'The timeline runs between 4 and 9 January. Each deposit occurred within that period.' },
  { name: 'The evidence', text: 'Branch staff observed and documented each visit. It is recorded and noted as evidence under reference B-12.' },
  { name: 'Why it matters', text: 'This indicates a reasonable belief that the deposits were split on purpose, and suggests they were likely coordinated.' },
]

const ROLES: [string, boolean, boolean, boolean][] = [
  ['Open cases and draft reports', true, false, true],
  ['Run the review', true, true, true],
  ['See every case and report', false, true, true],
  ['Read the audit trail', false, true, true],
  ['Approve a colleague’s report', false, false, true],
  ['Manage accounts', false, false, true],
]

const QUESTIONS = [
  ['Does a high grade mean a regulator will accept the report?', 'No. The review checks whether a report covers what reviewers look for. It can’t judge whether the suspicion is right, so an analyst still reads and decides.'],
  ['Does AEGIS send data to an AI company?', 'No. Detection and writing run on your own machine, and nothing is sent to an outside AI service.'],
  ['Where is the data kept?', 'In a database on the machine that runs AEGIS.'],
  ['Can someone approve their own report?', 'No. Approval always takes a second person with the admin role.'],
  ['What do I need to run it?', 'Python 3.11 and Node.js 18, or newer. There are no containers or database servers to install.'],
]

const clamp = (n: number, min = 0, max = 1) => Math.min(max, Math.max(min, n))

export default function ProductPage() {
  const [dark, setDark] = useState(false)
  const [active, setActive] = useState(0)
  const [included, setIncluded] = useState<boolean[]>(PARTS.map(() => false))
  const shield = useRef<SceneState>({ explode: 0, active: -1, dark: false })
  const statement = useRef<HTMLParagraphElement>(null)
  const tour = useRef<HTMLElement>(null)

  useEffect(() => setDark(localStorage.getItem('aegis_theme') === 'dark'), [])
  const chooseTheme = (d: boolean) => {
    setDark(d)
    localStorage.setItem('aegis_theme', d ? 'dark' : 'light')
  }

  useEffect(() => {
    let queued = 0
    const update = () => {
      queued = 0
      const vh = innerHeight
      if (statement.current) {
        const { top, height } = statement.current.getBoundingClientRect()
        const lit = clamp((vh * 0.8 - top) / (height + vh * 0.35)) * statement.current.children.length
        Array.from(statement.current.children).forEach((w, i) => { (w as HTMLElement).style.opacity = String(clamp(lit - i, 0.18, 1)) })
      }
      if (tour.current) {
        const { top, height } = tour.current.getBoundingClientRect()
        const p = clamp(-top / (height - vh))
        const step = Math.min(LAYERS.length - 1, Math.floor(clamp((p - 0.08) / 0.84) * LAYERS.length))
        shield.current.explode = clamp(p / 0.08) * clamp((1 - p) / 0.05)
        shield.current.active = p > 0.05 && p < 0.96 ? step : -1
        setActive(step)
      }
    }
    const onScroll = () => { queued ||= requestAnimationFrame(update) }
    update()
    addEventListener('scroll', onScroll, { passive: true })
    addEventListener('resize', onScroll)
    return () => {
      cancelAnimationFrame(queued)
      removeEventListener('scroll', onScroll)
      removeEventListener('resize', onScroll)
    }
  }, [])

  const goToLayer = (i: number) => {
    if (!tour.current) return
    const run = tour.current.offsetHeight - innerHeight
    scrollTo({ top: tour.current.offsetTop + run * (0.08 + (0.84 * (i + 0.5)) / LAYERS.length), behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
  }

  const result = useMemo(() => review([DRAFT, ...PARTS.filter((_, i) => included[i]).map((p) => p.text)].join(' ')), [included])

  return (
    <div className={css.page} data-theme={dark ? 'dark' : 'light'}>
      <header className={css.nav}>
        <nav aria-label="Main">
          <a href="#top" className={css.brand}><Mark />AEGIS</a>
          <div className={css.navLinks}>
            <a href="#inside">Inside</a>
            <a href="#review">Review</a>
            <a href="#patterns">Patterns</a>
            <a href="#roles">Roles</a>
            <a href="#questions">Questions</a>
          </div>
          <Link href={APP} className={css.navButton}>{HOSTED ? 'Sign in' : 'Run it'}</Link>
        </nav>
      </header>

      <main id="top">
        <section className={css.hero}>
          <h1>Reports that hold up.</h1>
          <p>AEGIS turns a suspicious activity case into a report that’s been tested before anyone else reads it.</p>
          <div className={css.actions}>
            <Link href={APP} className={css.button}>{HOSTED ? 'Open AEGIS' : 'Run AEGIS'}</Link>
            <a href="#inside" className={css.textLink}>See what’s inside</a>
          </div>
          <Scene3D kind="shield" dark={dark} className={css.heroScene} label="The AEGIS shield, made of metal, ceramic and glass layers, turning slowly" />
        </section>

        <section className={css.statement}>
          <p ref={statement} aria-label={STATEMENT}>
            {STATEMENT.split(' ').map((w, i) => <span key={i} aria-hidden>{w} </span>)}
          </p>
        </section>

        <section id="inside" ref={tour} className={css.tour}>
          <div className={css.tourPin}>
            <Scene3D kind="shield" dark={dark} stateRef={shield} className={css.tourScene} label="The shield separated into five layers: transactions, detection, narrative, quality and review" />
            <div className={css.tourCopy}>
              <h2>Five layers, one report.</h2>
              <ol>
                {LAYERS.map((l, i) => (
                  <li key={l.name} data-active={active === i}>
                    <button onClick={() => goToLayer(i)} aria-expanded={active === i}>{l.name}</button>
                    <div className={css.layerText}><p>{l.text}</p></div>
                  </li>
                ))}
              </ol>
            </div>
          </div>
        </section>

        <section id="review" className={css.review}>
          <div className={css.sectionHead}>
            <h2>Find the gap before they do.</h2>
            <p>Add what’s missing from this draft and watch the grade. These are the same rules AEGIS uses.</p>
          </div>
          <div className={css.reviewBody}>
            <div className={css.switches} role="group" aria-label="Parts of the draft">
              {PARTS.map((p, i) => (
                <label key={p.name}>
                  {p.name}
                  <input type="checkbox" role="switch" checked={included[i]} onChange={() => setIncluded(included.map((v, j) => (j === i ? !v : v)))} />
                </label>
              ))}
            </div>
            <div className={css.draft}>
              <p>{DRAFT} {PARTS.map((p, i) => included[i] && <span key={p.name}>{p.text} </span>)}</p>
            </div>
            <div className={css.grade} role="status">
              <svg viewBox="0 0 120 120" aria-hidden>
                <circle cx="60" cy="60" r="52" />
                <circle cx="60" cy="60" r="52" pathLength="100" style={{ strokeDashoffset: 100 - result.score * 100 }} />
              </svg>
              <strong>{result.grade}</strong>
              <span>{Math.round(result.score * 100)}%. {result.verdict}.</span>
            </div>
          </div>
        </section>

        <section id="patterns" className={css.patterns}>
          <div className={css.sectionHead}>
            <h2>See what one case can’t show you.</h2>
            <p>AEGIS compares every report with the rest. It groups cases that read alike, flags patterns that are rising, and points out customers who keep coming back.</p>
          </div>
          <Scene3D kind="network" dark={dark} className={css.networkScene} label="A network of customers and transactions. Three customers, in blue, are linked across cases. Drag or use the arrow keys to turn it." />
          <p className={css.hint}>Drag to look around.</p>
        </section>

        <section id="roles" className={css.roles}>
          <div className={css.sectionHead}>
            <h2>Two people on every approval.</h2>
            <p>Nobody signs off their own work. Each role sees only what it needs, and every action is logged.</p>
          </div>
          <div className={css.tableWrap}>
            <table>
              <thead><tr><td /><th scope="col">Analyst</th><th scope="col">Auditor</th><th scope="col">Admin</th></tr></thead>
              <tbody>
                {ROLES.map(([task, ...can]) => (
                  <tr key={task}><th scope="row">{task}</th>{can.map((yes, i) => <td key={i}>{yes ? <><span aria-hidden>✓</span><span className={css.hidden}>Yes</span></> : <span className={css.hidden}>No</span>}</td>)}</tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section id="questions" className={css.questions}>
          <h2>Questions.</h2>
          {QUESTIONS.map(([q, a]) => <details key={q}><summary>{q}</summary><p>{a}</p></details>)}
        </section>

        <section className={css.close}>
          <h2>Make the next one hold up.</h2>
          <Link href={APP} className={css.button}>{HOSTED ? 'Open AEGIS' : 'Run AEGIS'}</Link>
        </section>
      </main>

      <footer className={css.footer}>
        <div className={css.shade} aria-hidden />
        <div className={css.footerInner}>
          <div>
            <p className={css.tagline}>Reports tested<br />before they’re filed</p>
            <p className={css.copyright}>© 2026 AEGIS.</p>
            <div className={css.theme} role="group" aria-label="Appearance">
              <button aria-label="Light" aria-pressed={!dark} onClick={() => chooseTheme(false)}><Sun size={16} /></button>
              <button aria-label="Dark" aria-pressed={dark} onClick={() => chooseTheme(true)}><Moon size={16} /></button>
            </div>
          </div>
          <div className={css.columns}>
            <FooterColumn title="Product" links={[['Inside', '#inside'], ['Review', '#review'], ['Patterns', '#patterns'], ['Questions', '#questions']]} />
            <FooterColumn title="Project" links={[['GitHub', REPO], ['Architecture', `${REPO}/blob/main/ARCHITECTURE.md`], ['Deployment', `${REPO}/blob/main/DEPLOYMENT.md`]]} />
            <FooterColumn title="Access" links={[[HOSTED ? 'Sign in' : 'Run it', APP], ['Roles', '#roles']]} />
          </div>
        </div>
        <div className={css.wordmark} aria-hidden>aegis</div>
      </footer>
    </div>
  )
}

function FooterColumn({ title, links }: { title: string; links: [string, string][] }) {
  return (
    <nav aria-label={title}>
      <h3>{title}</h3>
      <ul>{links.map(([name, href]) => <li key={name}><Link href={href}>{name}</Link></li>)}</ul>
    </nav>
  )
}

function Mark() {
  return <svg viewBox="0 0 28 32" width="15" aria-hidden><path d="M14 1c4 3 8 4 12 4 1 12-3 21-12 26C5 26 1 17 2 5c4 0 8-1 12-4Z" fill="currentColor" /></svg>
}
