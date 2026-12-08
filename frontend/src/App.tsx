import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router'
import { AuthProvider, useAuth } from './auth/AuthContext'
import Layout from './components/Layout'
import { Spinner } from './components/ui'
import AdminAuditPage from './pages/AdminAuditPage'
import AdminUsersPage from './pages/AdminUsersPage'
import CaseQueuePage from './pages/CaseQueuePage'
import CaseWorkspacePage from './pages/CaseWorkspacePage'
import LoginPage from './pages/LoginPage'
import NewCasePage from './pages/NewCasePage'
import ReportsPage from './pages/ReportsPage'

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false, staleTime: 30_000 } },
})

/** Pages that need a login. The backend enforces roles; the UI only hides admin pages. */
function RequireAuth({ admin, children }: { admin?: boolean; children: ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) return <div className="p-8"><Spinner label="Loading…" /></div>
  if (!user) return <Navigate to="/login" replace />
  if (admin && user.role !== 'ADMIN') return <Navigate to="/cases" replace />
  return children
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route element={<RequireAuth><Layout /></RequireAuth>}>
              <Route path="/cases" element={<CaseQueuePage />} />
              <Route path="/cases/new" element={<NewCasePage />} />
              <Route path="/cases/:id" element={<CaseWorkspacePage />} />
              <Route path="/reports" element={<ReportsPage />} />
              <Route path="/admin/users" element={<RequireAuth admin><AdminUsersPage /></RequireAuth>} />
              <Route path="/admin/audit" element={<RequireAuth admin><AdminAuditPage /></RequireAuth>} />
            </Route>
            <Route path="*" element={<Navigate to="/cases" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  )
}
