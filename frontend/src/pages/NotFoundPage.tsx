import { AppShell } from '@/components/layout/AppShell'
import { Button } from '@/components/ui/Button'
import { EmptyState } from '@/components/ui/States'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import { Link } from 'react-router-dom'

/** Honest 404: no fake content, clear way back. */
export function NotFoundPage() {
  useDocumentTitle('Page not found')
  return (
    <AppShell pageTitle="Page not found" breadcrumbs={['Not found']}>
      <EmptyState
        title="This page does not exist"
        description="The address you opened is not one of the six MAINTAIN AI pages. Use the navigation on the left or return to the overview."
        icon={undefined}
        action={
          <Link to="/">
            <Button variant="primary">Back to Overview</Button>
          </Link>
        }
      />
    </AppShell>
  )
}
