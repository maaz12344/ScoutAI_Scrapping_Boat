import { Plus } from 'lucide-react';
import type { DashboardPageId } from '../types';

const PAGE_TITLES: Record<DashboardPageId, string> = {
  overview: 'Dashboard Overview',
  jobs: 'Scraping Jobs',
  results: 'Collected Results',
  sources: 'Configured Sources',
  schedules: 'Scheduled Tasks',
  integrations: 'Channels & Gmail',
  users: 'User Management',
  analytics: 'Analytics',
  'audit-logs': 'Audit Logs',
  settings: 'Settings',
};

interface TopBarProps {
  activePage: DashboardPageId;
  onNewResearch: () => void;
}

export function TopBar({ activePage, onNewResearch }: TopBarProps) {
  return (
    <header className="h-16 px-8 border-b border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 flex items-center justify-between gap-8 shrink-0">
      <div className="flex items-center gap-2 text-sm text-slate-500 dark:text-slate-400 min-w-0">
        <span className="whitespace-nowrap shrink-0">Workspace</span>
        <span aria-hidden="true">/</span>
        <span className="font-semibold text-slate-900 dark:text-slate-100 truncate">
          {PAGE_TITLES[activePage]}
        </span>
      </div>

      <button
        type="button"
        onClick={onNewResearch}
        className="flex items-center gap-2 px-4 py-2 text-xs font-medium text-white bg-teal-700 hover:bg-teal-800 rounded-lg transition-colors whitespace-nowrap shrink-0"
      >
        <Plus className="w-4 h-4" />
        New Research
      </button>
    </header>
  );
}
