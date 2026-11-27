import { Suspense, lazy } from 'react'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { AppShell } from '@/components/layout/AppShell'
import { SkeletonText } from '@/components/ui/Skeleton'

// ---------------------------------------------------------------------------
// Route-level code splitting (Stage 5 performance optimization).
// Each page is lazy-loaded so the initial route payload contains only the
// shell + Overview; heavy chart libraries (Recharts) and rarely-visited
// pages are fetched on demand. Suspense renders a meaningful skeleton that
// matches the page shell (never a blank flash).
// ---------------------------------------------------------------------------

const OverviewPage = lazy(() =>
  import('@/pages/OverviewPage').then((m) => ({ default: m.OverviewPage })),
)
const PredictPage = lazy(() =>
  import('@/pages/PredictPage').then((m) => ({ default: m.PredictPage })),
)
const BatchPage = lazy(() =>
  import('@/pages/BatchPage').then((m) => ({ default: m.BatchPage })),
)
const MonitoringPage = lazy(() =>
  import('@/pages/MonitoringPage').then((m) => ({ default: m.MonitoringPage })),
)
const AnalyticsPage = lazy(() =>
  import('@/pages/AnalyticsPage').then((m) => ({ default: m.AnalyticsPage })),
)
const ModelLabPage = lazy(() =>
  import('@/pages/ModelLabPage').then((m) => ({ default: m.ModelLabPage })),
)
const HistoryPage = lazy(() =>
  import('@/pages/HistoryPage').then((m) => ({ default: m.HistoryPage })),
)
const AboutPage = lazy(() =>
  import('@/pages/AboutPage').then((m) => ({ default: m.AboutPage })),
)
const NotFoundPage = lazy(() =>
  import('@/pages/NotFoundPage').then((m) => ({ default: m.NotFoundPage })),
)

function RouteFallback() {
  return (
    <AppShell pageTitle="Loading…" breadcrumbs={['MAINTAIN AI']}>
      <div role="status" aria-label="Page loading">
        <CardLessSkeleton />
      </div>
    </AppShell>
  )
}

function CardLessSkeleton() {
  return (
    <div className="space-y-4">
      <SkeletonText lines={2} />
      <div className="h-48 w-full rounded-card border border-line bg-white p-6">
        <SkeletonText lines={5} />
      </div>
      <div className="h-48 w-full rounded-card border border-line bg-white p-6">
        <SkeletonText lines={5} />
      </div>
    </div>
  )
}

/**
 * MAINTAIN AI — client-side routing (React Router).
 * Six Stage 4 routes plus the two Stage 5 additions (Batch Assessment,
 * Simulated Monitoring) match the approved navigation.
 */
export default function App() {
  return (
    <BrowserRouter>
      <Suspense fallback={<RouteFallback />}>
        <Routes>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/predict" element={<PredictPage />} />
          <Route path="/batch" element={<BatchPage />} />
          <Route path="/monitoring" element={<MonitoringPage />} />
          <Route path="/analytics" element={<AnalyticsPage />} />
          <Route path="/models" element={<ModelLabPage />} />
          <Route path="/history" element={<HistoryPage />} />
          <Route path="/about" element={<AboutPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </Suspense>
    </BrowserRouter>
  )
}
