/*
 * ZAFLA Sovereign Intelligence Platform v4
 * Application Router & Root Component
 * Classification: SOVEREIGN — FULL LIABILITY
 */

import React, { useState } from 'react'
import { Routes, Route } from 'react-router-dom'
import Layout from './components/Layout'
import AuthScreen from './components/AuthScreen'
import Dashboard from './components/Dashboard'
import Terminal from './components/Terminal'
import LegalWorkbench from './components/LegalWorkbench'
import Archive from './components/Archive'
import Settings from './components/Settings'
import { useZAFLAStore } from './store/useZAFLAStore'

const App: React.FC = () => {
  const user = useZAFLAStore((s) => s.user)
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false)

  // Unauthenticated users see only AuthScreen
  if (!user.token) {
    return <AuthScreen />
  }

  return (
    <Layout
      mobileSidebarOpen={mobileSidebarOpen}
      setMobileSidebarOpen={setMobileSidebarOpen}
    >
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/terminal" element={<Terminal />} />
        <Route path="/legal" element={<LegalWorkbench />} />
        <Route path="/archive" element={<Archive />} />
        <Route path="/settings" element={<Settings />} />
      </Routes>
    </Layout>
  )
}

export default App
