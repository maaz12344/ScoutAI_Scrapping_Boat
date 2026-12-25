import { useEffect, useState } from 'react';
import { apiClient } from '../lib/api';
import type { AuditEntry, UserProfile, UserRole } from '../types';

interface UsersPageProps {
  currentUser: UserProfile;
}

export function UsersPage({ currentUser }: UsersPageProps) {
  const [users, setUsers] = useState<UserProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function loadUsers() {
    setLoading(true);
    setError(null);
    try {
      const data = await apiClient.listUsersAdmin();
      setUsers(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load users.');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadUsers();
  }, []);

  async function handleRoleChange(userId: number, role: UserRole) {
    setError(null);
    try {
      await apiClient.updateUserAdmin(userId, { role });
      await loadUsers();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Role update failed.');
    }
  }

  async function handleToggleActive(user: UserProfile) {
    setError(null);
    try {
      await apiClient.updateUserAdmin(user.id, { is_active: !user.is_active });
      await loadUsers();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Status update failed.');
    }
  }

  return (
    <div className="space-y-4">
      {error && (
        <p role="alert" className="text-xs text-red-600 dark:text-red-400">
          {error}
        </p>
      )}
      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl overflow-hidden">
        {loading ? (
          <div className="p-6 h-32 animate-pulse" />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-xs font-medium text-slate-500 dark:text-slate-400">
                  <th className="py-3 px-6">ID</th>
                  <th className="py-3 px-4">Name</th>
                  <th className="py-3 px-4">Account Identity</th>
                  <th className="py-3 px-4">Role</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-6 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70 text-sm">
                {users.map((u) => (
                  <tr key={u.id}>
                    <td className="py-3 px-6 font-mono tabular-nums">#{u.id}</td>
                    <td className="py-3 px-4 font-medium">{u.display_name}</td>
                    <td className="py-3 px-4 text-xs text-slate-600 dark:text-slate-400">
                      {u.email || `Telegram #${u.telegram_user_id}`}
                    </td>
                    <td className="py-3 px-4">
                      <select
                        value={u.role}
                        aria-label={`Role for ${u.display_name}`}
                        onChange={(e) => handleRoleChange(u.id, e.target.value as UserRole)}
                        className="px-2 py-1 text-xs rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950"
                      >
                        <option value="admin">admin</option>
                        <option value="user">user</option>
                      </select>
                    </td>
                    <td className="py-3 px-4 text-xs font-medium">
                      <span className={u.is_active ? 'text-emerald-700 dark:text-emerald-400' : 'text-red-600'}>
                        {u.is_active ? 'Active' : 'Inactive'}
                      </span>
                    </td>
                    <td className="py-3 px-6 text-right">
                      <button
                        type="button"
                        disabled={u.id === currentUser.id}
                        onClick={() => handleToggleActive(u)}
                        className="px-3 py-1 text-xs font-medium border border-slate-200 dark:border-slate-700 rounded hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 whitespace-nowrap"
                      >
                        {u.is_active ? 'Deactivate' : 'Activate'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

export function AuditLogsPage() {
  const [logs, setLogs] = useState<AuditEntry[]>([]);
  const [filter, setFilter] = useState('');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiClient
      .listAuditLogsAdmin()
      .then(setLogs)
      .catch((err) => setError(err instanceof Error ? err.message : 'Unable to fetch audit logs.'));
  }, []);

  const visible = logs.filter((item) => {
    const needle = filter.trim().toLowerCase();
    if (!needle) return true;
    return (
      item.action.toLowerCase().includes(needle) ||
      item.details.toLowerCase().includes(needle) ||
      item.status.toLowerCase().includes(needle)
    );
  });

  return (
    <div className="space-y-4">
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4">
        <input
          type="text"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          placeholder="Filter audit logs by action, status, or detail..."
          className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950"
        />
      </div>

      {error && (
        <p role="alert" className="text-xs text-red-600 dark:text-red-400">
          {error}
        </p>
      )}

      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl overflow-hidden">
        {visible.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500 dark:text-slate-400">
            No audit events recorded yet.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-xs font-medium text-slate-500 dark:text-slate-400">
                  <th className="py-3 px-6">Time</th>
                  <th className="py-3 px-4">Action</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-6">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70 text-sm">
                {visible.map((row) => (
                  <tr key={row.id}>
                    <td className="py-3 px-6 font-mono tabular-nums text-xs text-slate-500 dark:text-slate-400 whitespace-nowrap">
                      {new Date(row.created_at).toLocaleString()}
                    </td>
                    <td className="py-3 px-4 font-mono text-xs">{row.action}</td>
                    <td className="py-3 px-4 text-xs font-medium">
                      <span
                        className={
                          row.status === 'success'
                            ? 'text-emerald-700 dark:text-emerald-400'
                            : 'text-red-600 dark:text-red-400'
                        }
                      >
                        {row.status}
                      </span>
                    </td>
                    <td className="py-3 px-6 text-xs text-slate-700 dark:text-slate-300">
                      {row.details}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
