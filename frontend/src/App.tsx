import { Navigate, Route, Routes } from 'react-router-dom'

import { AllThreadsPage } from './pages/AllThreadsPage'
import { DashboardPage } from './pages/DashboardPage'
import { PricingPage } from './pages/PricingPage'
import { ProjectPage } from './pages/ProjectPage'
import { ThreadPage } from './pages/ThreadPage'
import { SilentThreadsProvider } from './state/silentThreads'

function App() {
  return (
    <SilentThreadsProvider>
      <Routes>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/pricing" element={<PricingPage />} />
        <Route path="/threads" element={<AllThreadsPage />} />
        <Route path="/projects/:projectId" element={<ProjectPage />} />
        <Route path="/threads/:threadId" element={<ThreadPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </SilentThreadsProvider>
  )
}

export default App
