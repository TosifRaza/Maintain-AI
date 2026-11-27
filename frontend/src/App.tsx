import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { OverviewPage } from '@/pages/OverviewPage'
import { PredictPage } from '@/pages/PredictPage'
import { AnalyticsPage } from '@/pages/AnalyticsPage'
import { ModelLabPage } from '@/pages/ModelLabPage'
import { HistoryPage } from '@/pages/HistoryPage'
import { AboutPage } from '@/pages/AboutPage'
import { NotFoundPage } from '@/pages/NotFoundPage'

/**
 * MAINTAIN AI — client-side routing (React Router).
 * Six routes matching the approved UI/UX specification (docs/05).
 */
export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<OverviewPage />} />
        <Route path="/predict" element={<PredictPage />} />
        <Route path="/analytics" element={<AnalyticsPage />} />
        <Route path="/models" element={<ModelLabPage />} />
        <Route path="/history" element={<HistoryPage />} />
        <Route path="/about" element={<AboutPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </BrowserRouter>
  )
}
