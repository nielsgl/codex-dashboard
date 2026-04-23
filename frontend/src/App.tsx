import { Navigate, Route, Routes } from 'react-router-dom'

import { LiveStatusBadge } from './components/LiveStatusBadge'
import { useLiveRefresh } from './liveRefresh'
import { AllThreadsPage } from './pages/AllThreadsPage'
import { DashboardPage } from './pages/DashboardPage'
import { PricingPage } from './pages/PricingPage'
import { ProjectPage } from './pages/ProjectPage'
import { SearchPage } from './pages/SearchPage'
import { ThreadPage } from './pages/ThreadPage'
import { SilentThreadsProvider } from './state/silentThreads'

function App() {
  const live = useLiveRefresh()

  return (
    <SilentThreadsProvider>
      <LiveStatusBadge connection={live.connection} lastRefreshAt={live.lastRefreshAt} />
      <Routes>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/pricing" element={<PricingPage />} />
        <Route path="/threads" element={<AllThreadsPage />} />
        <Route path="/search" element={<SearchPage />} />
        <Route path="/projects/:projectId" element={<ProjectPage />} />
        <Route path="/threads/:threadId" element={<ThreadPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </SilentThreadsProvider>
  )
}

export default App
