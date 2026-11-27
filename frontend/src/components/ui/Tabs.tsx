import { useId, useState, type ReactNode } from 'react'
import { cn } from '@/utils/cn'

interface TabsProps {
  tabs: Array<{ id: string; label: string; content: ReactNode }>
  ariaLabel: string
  initialTab?: string
  className?: string
}

/**
 * Accessible tab strip (WAI-ARIA authoring practices): role=tablist,
 * roving tabindex, Arrow Left/Right/Home/End keyboard navigation,
 * aria-selected/aria-controls wiring.
 */
export function Tabs({ tabs, ariaLabel, initialTab, className }: TabsProps) {
  const activeId = initialTab ?? tabs[0]?.id
  const [selected, setSelected] = useState<string>(activeId)
  const baseId = useId()

  const selectedIndex = Math.max(0, tabs.findIndex((t) => t.id === selected))

  function onKeyDown(event: React.KeyboardEvent<HTMLButtonElement>) {
    const last = tabs.length - 1
    let next: number | null = null
    switch (event.key) {
      case 'ArrowRight':
        next = selectedIndex === last ? 0 : selectedIndex + 1
        break
      case 'ArrowLeft':
        next = selectedIndex === 0 ? last : selectedIndex - 1
        break
      case 'Home':
        next = 0
        break
      case 'End':
        next = last
        break
      default:
        return
    }
    event.preventDefault()
    setSelected(tabs[next].id)
    document.getElementById(`${baseId}-tab-${tabs[next].id}`)?.focus()
  }

  return (
    <div className={className}>
      <div role="tablist" aria-label={ariaLabel} className="flex flex-wrap gap-1 border-b border-line">
        {tabs.map((tab) => {
          const isSelected = tab.id === selected
          return (
            <button
              key={tab.id}
              id={`${baseId}-tab-${tab.id}`}
              role="tab"
              type="button"
              aria-selected={isSelected}
              aria-controls={`${baseId}-panel-${tab.id}`}
              tabIndex={isSelected ? 0 : -1}
              onKeyDown={onKeyDown}
              onClick={() => setSelected(tab.id)}
              className={cn(
                '-mb-px rounded-t-control border-b-2 px-4 py-2.5 text-caption font-medium transition-colors',
                isSelected
                  ? 'border-teal-600 text-teal-700'
                  : 'border-transparent text-muted hover:text-ink hover:bg-workspace',
              )}
            >
              {tab.label}
            </button>
          )
        })}
      </div>
      {tabs.map((tab) => (
        <div
          key={tab.id}
          id={`${baseId}-panel-${tab.id}`}
          role="tabpanel"
          aria-labelledby={`${baseId}-tab-${tab.id}`}
          hidden={tab.id !== selected}
          tabIndex={0}
          className="pt-6 focus-visible:outline focus-visible:outline-2 focus-visible:outline-teal-600"
        >
          {tab.id === selected && tab.content}
        </div>
      ))}
    </div>
  )
}
