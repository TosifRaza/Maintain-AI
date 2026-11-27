import { useEffect, useRef, useState, type ReactNode } from 'react'
import { X, Menu, Cpu } from 'lucide-react'
import { NavLink } from 'react-router-dom'
import { cn } from '@/utils/cn'
import { ReadinessIndicator } from './ReadinessIndicator'
import { Button } from '@/components/ui/Button'
import { NAV_ITEMS } from './nav'

function NavLinks({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <nav aria-label="Main navigation" className="flex-1 px-3 pb-4">
      <ul className="space-y-1">
        {NAV_ITEMS.map((item) => (
          <li key={item.to}>
            <NavLink
              to={item.to}
              end={item.to === '/'}
              onClick={onNavigate}
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-3 rounded-control px-3 py-2.5 text-body transition-colors',
                  isActive
                    ? 'bg-teal-700 font-medium text-white'
                    : 'text-slate-200 hover:bg-navy-700 hover:text-white',
                )
              }
              aria-label={`${item.label} — ${item.description}`}
            >
              {({ isActive }) => (
                <>
                  <item.icon aria-hidden="true" className={cn('h-5 w-5 shrink-0', isActive ? 'text-white' : 'text-slate-300')} />
                  <span className="flex flex-col">
                    <span>{item.label}</span>
                    <span className={cn('text-micro', isActive ? 'text-teal-100' : 'text-slate-400')}>
                      {item.description}
                    </span>
                  </span>
                </>
              )}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  )
}

function Brand() {
  return (
    <div className="flex items-center gap-3 px-5 pt-6 pb-2">
      <span
        aria-hidden="true"
        className="flex h-9 w-9 items-center justify-center rounded-card bg-teal-700 text-white"
      >
        <Cpu className="h-5 w-5" />
      </span>
      <div>
        <p className="text-body font-semibold tracking-tight text-white">MAINTAIN AI</p>
        <p className="text-micro text-slate-400">Predictive Maintenance Intelligence</p>
      </div>
    </div>
  )
}

/**
 * Application shell: fixed navy sidebar on desktop (>= lg), collapsible
 * drawer on smaller screens, top bar with breadcrumb + page title and the
 * backend/model readiness indicator.
 */
export function AppShell({
  pageTitle,
  breadcrumbs,
  actions,
  children,
}: {
  pageTitle: string
  breadcrumbs: string[]
  actions?: ReactNode
  children: ReactNode
}) {
  const [drawerOpen, setDrawerOpen] = useState(false)
  const drawerPanelRef = useRef<HTMLDivElement>(null)
  const menuButtonRef = useRef<HTMLButtonElement>(null)

  // Stage 5 accessibility fix: the mobile drawer is a modal dialog, so it
  // must receive focus when opened, close on Escape, and return focus to the
  // opener when dismissed (WCAG 2.1.2 / ARIA dialog pattern).
  useEffect(() => {
    if (!drawerOpen) return
    // Capture the current node so the cleanup restores focus to the same
    // button that opened the drawer, even if the ref is reassigned later.
    const menuButton = menuButtonRef.current
    const panel = drawerPanelRef.current
    const first = panel?.querySelector<HTMLElement>('a[href], button:not([disabled])')
    ;(first ?? panel)?.focus()

    function onKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') setDrawerOpen(false)
    }
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('keydown', onKeyDown)
      menuButton?.focus()
    }
  }, [drawerOpen])

  return (
    <div className="min-h-screen bg-workspace">
      <a
        href="#main-content"
        className="sr-only-focusable fixed left-2 top-2 z-[60] rounded-control bg-teal-700 px-3 py-2 text-caption font-medium text-white"
      >
        Skip to main content
      </a>

      {/* Desktop sidebar */}
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-64 flex-col border-r border-navy-800 bg-navy lg:flex">
        <Brand />
        <NavLinks />
        <div className="border-t border-navy-800 px-4 py-3">
          <ReadinessIndicator className="!text-slate-400" />
        </div>
      </aside>

      {/* Mobile drawer */}
      {drawerOpen && (
        <div className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation menu">
          <div className="absolute inset-0 bg-navy/60" aria-hidden="true" onClick={() => setDrawerOpen(false)} />
          <div ref={drawerPanelRef} tabIndex={-1} className="absolute inset-y-0 left-0 flex w-72 flex-col bg-navy shadow-pop outline-none">
            <div className="flex items-center justify-between pr-3">
              <Brand />
              <button
                type="button"
                onClick={() => setDrawerOpen(false)}
                aria-label="Close navigation menu"
                className="rounded-control p-2 text-slate-200 hover:bg-navy-700 hover:text-white"
              >
                <X aria-hidden="true" className="h-5 w-5" />
              </button>
            </div>
            <NavLinks onNavigate={() => setDrawerOpen(false)} />
            <div className="border-t border-navy-800 px-4 py-3">
              <ReadinessIndicator />
            </div>
          </div>
        </div>
      )}

      <div className="lg:pl-64">
        {/* Top bar */}
        <header className="sticky top-0 z-30 border-b border-line bg-white/95 backdrop-blur">
          <div className="flex items-center gap-3 px-4 py-3 sm:px-6">
            <Button
              ref={menuButtonRef}
              variant="secondary"
              size="sm"
              className="lg:hidden !px-2"
              onClick={() => setDrawerOpen(true)}
              aria-label="Open navigation menu"
              aria-expanded={drawerOpen}
            >
              <Menu aria-hidden="true" className="h-5 w-5" />
            </Button>
            <div className="min-w-0">
              <nav aria-label="Breadcrumb" className="hidden sm:block">
                <ol className="flex list-none gap-1 text-micro text-muted">
                  {breadcrumbs.map((crumb, i) => (
                    <li key={crumb} className="flex items-center gap-1">
                      {i > 0 && <span aria-hidden="true">/</span>}
                      <span aria-current={i === breadcrumbs.length - 1 ? 'page' : undefined}>
                        {crumb}
                      </span>
                    </li>
                  ))}
                </ol>
              </nav>
              <h1 className="truncate text-headline font-semibold tracking-tight text-ink">
                {pageTitle}
              </h1>
            </div>
            <div className="ml-auto flex items-center gap-2">{actions}</div>
          </div>
        </header>

        <main
          id="main-content"
          tabIndex={-1}
          className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8 focus:outline-none"
        >
          {children}
        </main>

        <footer className="mx-auto max-w-7xl px-4 pb-8 sm:px-6 lg:px-8">
          <p className="border-t border-line pt-4 text-micro text-muted">
            MAINTAIN AI — MCA final-year project prototype. Predictions come from the
            checksum-verified Stage 2 Decision Tree on the synthetic AI4I 2020 benchmark; an
            estimated score is not a guaranteed real-world failure probability, and a No Failure
            result does not imply safe operation.
          </p>
        </footer>
      </div>
    </div>
  )
}
