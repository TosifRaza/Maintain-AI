import {
  LayoutDashboard,
  Activity,
  BarChart3,
  FlaskConical,
  History,
  Info,
} from 'lucide-react'

/** Sidebar navigation model (docs/05 routes). Kept out of AppShell so the
 * shell file only exports components (fast-refresh friendly). */
export const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, description: 'Operations dashboard' },
  { to: '/predict', label: 'Failure Prediction', icon: Activity, description: 'Machine health assessment' },
  { to: '/analytics', label: 'Dataset Analytics', icon: BarChart3, description: 'AI4I 2020 dataset' },
  { to: '/models', label: 'Model Lab', icon: FlaskConical, description: 'Evaluation evidence' },
  { to: '/history', label: 'Prediction History', icon: History, description: 'Saved assessments' },
  { to: '/about', label: 'About Project', icon: Info, description: 'Academic context' },
] as const
