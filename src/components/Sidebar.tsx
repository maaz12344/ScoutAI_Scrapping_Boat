import {
  Activity,
  BarChart3,
  Clock,
  Database,
  FileSearch,
  Globe,
  LayoutDashboard,
  Link2,
  LogOut,
  ScrollText,
  Settings,
  Users,
} from 'lucide-react';
import type { DashboardPageId, UserProfile } from '../types';

interface SidebarProps {
  activePage: DashboardPageId;
  onSelectPage: (page: DashboardPageId) => void;
  user: UserProfile;
  onSignOut: () => void;
}

const NAV_ITEMS: Array<{
  id: DashboardPageId;
  label: string;
  icon: typeof LayoutDashboard;
  adminOnly?: boolean;
}> = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'jobs', label: 'Scraping Jobs', icon: Activity },
  { id: 'results', label: 'Collected Results', icon: FileSearch },
  { id: 'sources', label: 'Configured Sources', icon: Globe },
  { id: 'schedules', label: 'Scheduled Tasks', icon: Clock },
  { id: 'integrations', label: 'Channels & Gmail', icon: Link2 },
  { id: 'analytics', label: 'Analytics', icon: BarChart3 },
  { id: 'users', label: 'User Management', icon: Users, adminOnly: true },
  { id: 'audit-logs', label: 'Audit Logs', icon: ScrollText, adminOnly: true },
  { id: 'settings', label: 'Settings', icon: Settings },
];

export function Sidebar({ activePage, onSelectPage, user, onSignOut }: SidebarProps) {
  return (
    <aside className="w-64 shrink-0 border-r border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 flex flex-col justify-between min-h-screen">
      <div>
        <div className="h-16 px-6 flex items-center border-b border-slate-200 dark:border-slate-800">
          <div className="flex items-center gap-2.5">
            <Database className="w-5 h-5 text-teal-700 dark:text-teal-400 shrink-0" />
            <span className="text-lg font-semibold tracking-tight text-slate-900 dark:text-slate-100 whitespace-nowrap shrink-0">
              ScoutAI
            </span>
          </div>
        </div>

        <nav aria-label="Dashboard Navigation" className="p-3 space-y-1">
          {NAV_ITEMS.filter((item) => !item.adminOnly || user.role === 'admin').map((item) => {
            const Icon = item.icon;
            const isActive = activePage === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onSelectPage(item.id)}
                className={`w-full flex items-center gap-3 px-3 py-2.5 text-sm font-medium rounded-lg transition-colors text-left whitespace-nowrap shrink-0 ${
                  isActive
                    ? 'bg-teal-50 text-teal-800 dark:bg-teal-950/60 dark:text-teal-300'
                    : 'text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800/70 hover:text-slate-900 dark:hover:text-slate-100'
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </nav>
      </div>

      <div className="p-4 border-t border-slate-200 dark:border-slate-800">
        <div className="mb-3 px-2">
          <p className="text-sm font-medium text-slate-900 dark:text-slate-100 truncate">
            {user.display_name}
          </p>
          <p className="text-xs text-slate-500 dark:text-slate-400 truncate">
            {user.email || `Telegram #${user.telegram_user_id}`} · {user.role}
          </p>
        </div>
        <button
          type="button"
          onClick={onSignOut}
          className="w-full flex items-center justify-center gap-2 px-3 py-2 text-xs font-medium text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-slate-700 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors whitespace-nowrap shrink-0"
        >
          <LogOut className="w-3.5 h-3.5" />
          Sign Out
        </button>
      </div>
    </aside>
  );
}
