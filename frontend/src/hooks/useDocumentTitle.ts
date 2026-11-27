import { useEffect } from 'react'

/** Sets a meaningful document title per page (accessibility & navigation). */
export function useDocumentTitle(title: string): void {
  useEffect(() => {
    document.title = `${title} · MAINTAIN AI`
  }, [title])
}
