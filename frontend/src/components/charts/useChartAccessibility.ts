import { useEffect, useRef } from 'react'

/**
 * Stage 5 accessibility hook for Recharts-based charts.
 *
 * Recharts renders its own <svg> (plus a wrapper div) without an accessible
 * name, which axe-core flags as svg-img-alt / svg-non-empty-title /
 * non-empty-title violations. This hook injects the chart's accessible name
 * in three places after mount/updates:
 * - the recharts wrapper div gets aria-label + role="img";
 * - the inner <svg> gets role="img" + aria-label;
 * - a real <title> child element is inserted into the <svg>.
 *
 * Screen-reader users therefore get the same description that sighted users
 * get from the surrounding ChartCard summary (WCAG 1.1.1).
 */
export function useChartAccessibility(label: string): React.RefObject<HTMLDivElement> {
  const containerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const container = containerRef.current
    if (!container) return

    // Recharts renders its legend icons asynchronously (ResponsiveContainer
    // measures first), so a mount-time pass is not enough: apply now AND
    // re-apply whenever the chart subtree mutates, disconnecting on unmount.
    const apply = () => {
      const wrapper = container.querySelector<HTMLElement>('.recharts-wrapper') ?? container
      wrapper.setAttribute('role', 'img')
      wrapper.setAttribute('aria-label', label)

      // Recharts marks individual graphic elements (pie sectors, bars) as
      // role="img" without an accessible name, which axe flags as
      // svg-img-alt. Give each named element its own honest name derived
      // from the data it represents.
      for (const el of Array.from(container.querySelectorAll<SVGElement>('[role="img"]'))) {
        if (el.tagName.toLowerCase() === 'svg') continue
        const name = el.getAttribute('name') ?? el.getAttribute('data-name')
        if (name && !el.getAttribute('aria-label')) {
          el.setAttribute('aria-label', name)
        }
        if (!el.querySelector('title') && name) {
          const title = document.createElementNS('http://www.w3.org/2000/svg', 'title')
          title.textContent = name
          el.insertBefore(title, el.firstChild)
        }
      }

      const svgs = Array.from(container.querySelectorAll<SVGElement>('svg'))
      for (const svg of svgs) {
        // Legend-item icon svgs are decorative: hide them from the
        // accessibility tree (their series names are already text content).
        // (Recharts renders legend icons via Surface, i.e. the same
        // `recharts-surface` class as the main chart, so they are identified
        // by their position inside the legend wrapper.)
        if (svg.closest('.recharts-legend-wrapper')) {
          svg.setAttribute('aria-hidden', 'true')
          continue
        }
        // The main chart surface gets the chart's accessible name.
        svg.setAttribute('role', 'img')
        svg.setAttribute('aria-label', label)
        const existingTitle = svg.querySelector(':scope > title')
        if (!existingTitle) {
          const title = document.createElementNS('http://www.w3.org/2000/svg', 'title')
          title.textContent = label
          svg.insertBefore(title, svg.firstChild)
        }
      }
    }

    apply()
    const observer = new MutationObserver(() => apply())
    observer.observe(container, { childList: true, subtree: true })
    return () => observer.disconnect()
  })

  return containerRef
}
