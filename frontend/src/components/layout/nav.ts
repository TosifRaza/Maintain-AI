import {
  LayoutDashboard,
  Activity,
  BarChart3,
  FlaskConical,
  History,
  UploadCloud,
  MonitorDot,
  Info,
} from 'lucide-react'

/** Sidebar navigation model (docs/05 routes + Stage 5 additions). Kept out
 * of AppShell so the shell file only exports components (fast-refresh
 * friendly). Stage 5 adds Batch Assessment and the explicitly SIMULATED
 * monitoring replay; every entry maps to a real, working page. */
export const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, description: 'Operations dashboard' },
  { to: '/predict', label: 'Failure Prediction', icon: Activity, description: 'Machine health assessment' },
  { to: '/batch', label: 'Batch Assessment', icon: UploadCloud, description: 'CSV upload, non-persisting' },
  { to: '/monitoring', label: 'Simulated Monitoring', icon: MonitorDot, description: 'Replay demo — simulated' },
  { to: '/analytics', label: 'Dataset Analytics', icon: BarChart3, description: 'AI4I 2020 dataset' },
  { to: '/models', label: 'Model Lab', icon: FlaskConical, description: 'Evaluation evidence' },
  { to: '/history', label: 'Prediction History', icon: History, description: 'Saved assessments' },
  { to: '/about', label: 'About Project', icon: Info, description: 'Academic context' },
] as const
