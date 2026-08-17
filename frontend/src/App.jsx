import { Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider, useAuth } from './context/AuthContext'
import AppLayout from './layouts/AppLayout'
import { Loading } from './components/ui'

import BulkUpload from './pages/BulkUpload'
import CustomerDetail from './pages/CustomerDetail'
import Dashboard from './pages/Dashboard'
import DataQuality from './pages/DataQuality'
import Explorer from './pages/Explorer'
import Login from './pages/Login'
import ModelPerformance from './pages/ModelPerformance'
import OutreachQueue from './pages/OutreachQueue'
import Prediction from './pages/Prediction'
import Reports from './pages/Reports'
import Settings from './pages/Settings'

/**
 * Route guard. This is convenience only - the real enforcement is on the
 * FastAPI endpoints, which return 403 regardless of what the browser renders
 * (spec section 22).
 */
function Protected({ children, nav }) {
  const { user, loading, navigation } = useAuth()
  if (loading) return <Loading label="Restoring your session…" className="min-h-screen" />
  if (!user) return <Navigate to="/login" replace />
  if (nav && navigation.length && !navigation.includes(nav)) {
    return (
      <div className="card card-pad">
        <h2 className="text-sm font-semibold text-slate-900">Not available for your role</h2>
        <p className="mt-1 text-sm text-slate-600">
          Your account does not have access to this page. Contact an administrator
          if you believe this is a mistake.
        </p>
      </div>
    )
  }
  return children
}

function PublicOnly({ children }) {
  const { user, loading } = useAuth()
  if (loading) return <Loading label="Loading…" className="min-h-screen" />
  return user ? <Navigate to="/" replace /> : children
}

function Router() {
  return (
    <Routes>
      <Route path="/login" element={<PublicOnly><Login /></PublicOnly>} />
      <Route element={<Protected><AppLayout /></Protected>}>
        <Route index element={<Protected nav="dashboard"><Dashboard /></Protected>} />
        <Route path="prediction" element={<Protected nav="prediction"><Prediction /></Protected>} />
        <Route path="outreach" element={<Protected nav="outreach"><OutreachQueue /></Protected>} />
        <Route path="explorer" element={<Protected nav="explorer"><Explorer /></Protected>} />
        <Route path="customers/:customerId" element={<Protected><CustomerDetail /></Protected>} />
        <Route path="bulk-upload" element={<Protected nav="bulk-upload"><BulkUpload /></Protected>} />
        <Route path="data-quality" element={<Protected nav="data-quality"><DataQuality /></Protected>} />
        <Route path="model-performance" element={<Protected nav="model-performance"><ModelPerformance /></Protected>} />
        <Route path="reports" element={<Protected nav="reports"><Reports /></Protected>} />
        <Route path="settings" element={<Protected nav="settings"><Settings /></Protected>} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

export default function App() {
  return (
    <AuthProvider>
      <Router />
    </AuthProvider>
  )
}
