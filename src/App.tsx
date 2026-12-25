import { useCallback, useEffect, useState } from 'react';
import { AuthGate } from './components/AuthGate';
import { Sidebar } from './components/Sidebar';
import { TopBar } from './components/TopBar';
import { apiClient, setAuthToken } from './lib/api';
import { AuditLogsPage, UsersPage } from './pages/AdminOpsPages';
import { AnalyticsPage } from './pages/AnalyticsPage';
import { IntegrationsPage } from './pages/IntegrationsPage';
import { JobsPage } from './pages/JobsPage';
import { OverviewPage } from './pages/OverviewPage';
import { ResultsPage } from './pages/ResultsPage';
import { SchedulesPage } from './pages/SchedulesPage';
import { SettingsPage } from './pages/SettingsPage';
import { SourcesPage } from './pages/SourcesPage';
import type { DashboardOverview, DashboardPageId, ScrapingJob, UserProfile } from './types';

export function App() {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [activePage, setActivePage] = useState<DashboardPageId>('overview');
  const [darkMode, setDarkMode] = useState(false);
  const [overview, setOverview] = useState<DashboardOverview | null>(null);
  const [jobs, setJobs] = useState<ScrapingJob[]>([]);
  const [loadingData, setLoadingData] = useState(false);

  useEffect(() => {
    document.documentElement.classList.toggle('dark', darkMode);
  }, [darkMode]);

  const refreshWorkspace = useCallback(async () => {
    if (!user) return;
    setLoadingData(true);
    try {
      const [ov, jobList] = await Promise.all([apiClient.getOverview(), apiClient.listJobs()]);
      setOverview(ov);
      setJobs(jobList);
    } finally {
      setLoadingData(false);
    }
  }, [user]);

  useEffect(() => {
    if (user) {
      refreshWorkspace();
    }
  }, [user, refreshWorkspace]);

  function handleSignOut() {
    setAuthToken(null);
    setUser(null);
    setOverview(null);
    setJobs([]);
    setActivePage('overview');
  }

  if (!user) {
    return <AuthGate onAuthenticated={(authedUser) => setUser(authedUser)} />;
  }

  return (
    <div className="min-h-screen flex bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100">
      <Sidebar
        activePage={activePage}
        onSelectPage={setActivePage}
        user={user}
        onSignOut={handleSignOut}
      />

      <div className="flex-1 flex flex-col min-w-0">
        <TopBar activePage={activePage} onNewResearch={() => setActivePage('jobs')} />

        <main className="flex-1 p-8 max-w-7xl w-full mx-auto">
          {activePage === 'overview' && (
            <OverviewPage
              overview={overview}
              loading={loadingData}
              onRefresh={refreshWorkspace}
              onNavigate={setActivePage}
            />
          )}
          {activePage === 'jobs' && (
            <JobsPage jobs={jobs} loading={loadingData} onRefresh={refreshWorkspace} />
          )}
          {activePage === 'results' && <ResultsPage />}
          {activePage === 'sources' && <SourcesPage user={user} />}
          {activePage === 'schedules' && <SchedulesPage onJobTriggered={refreshWorkspace} />}
          {activePage === 'integrations' && <IntegrationsPage />}
          {activePage === 'analytics' && (
            <AnalyticsPage jobs={jobs} onNavigate={setActivePage} />
          )}
          {activePage === 'users' && user.role === 'admin' && <UsersPage currentUser={user} />}
          {activePage === 'audit-logs' && user.role === 'admin' && <AuditLogsPage />}
          {activePage === 'settings' && (
            <SettingsPage
              user={user}
              darkMode={darkMode}
              onToggleTheme={() => setDarkMode((prev) => !prev)}
              onUserUpdated={setUser}
            />
          )}
        </main>
      </div>
    </div>
  );
}
export default App;
