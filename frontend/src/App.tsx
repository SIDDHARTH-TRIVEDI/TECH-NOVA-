import { lazy, Suspense, useEffect, type ComponentType } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { LogoMark } from './components/bits'
import { NotFound, Shell } from './layout/Shell'
import { useAuth } from './lib/auth'
import { ChangePassword } from './pages/ChangePassword'
import { Landing } from './pages/Landing'
import { Login } from './pages/Login'

const page = <K extends string>(load: () => Promise<Record<K, ComponentType>>, name: K) => lazy(async () => ({ default: (await load())[name] }))
const Overview = page(() => import('./pages/Overview'), 'Overview')
const Radar = page(() => import('./pages/Radar'), 'Radar')
const Vulnerabilities = page(() => import('./pages/Vulnerabilities'), 'Vulnerabilities')
const EarlyWarning = page(() => import('./pages/EarlyWarning'), 'EarlyWarning')
const Analytics = page(() => import('./pages/Analytics'), 'Analytics')
const Copilot = page(() => import('./pages/Copilot'), 'Copilot')
const Graph = page(() => import('./pages/Graph'), 'Graph')
const Sharing = page(() => import('./pages/Sharing'), 'Sharing')
const Incidents = page(() => import('./pages/Incidents'), 'Incidents')
const IncidentPage = page(() => import('./pages/IncidentPage'), 'IncidentPage')
const Response = page(() => import('./pages/Response'), 'Response')
const Rooms = page(() => import('./pages/Rooms'), 'Rooms')
const RoomPage = page(() => import('./pages/RoomPage'), 'RoomPage')
const Evidence = page(() => import('./pages/Evidence'), 'Evidence')
const EvidencePage = page(() => import('./pages/EvidencePage'), 'EvidencePage')
const Custody = page(() => import('./pages/Custody'), 'Custody')
const IntegrityLab = page(() => import('./pages/IntegrityLab'), 'IntegrityLab')
const Investigations = page(() => import('./pages/Investigations'), 'Investigations')
const InvestigationPage = page(() => import('./pages/InvestigationPage'), 'InvestigationPage')
const Twin = page(() => import('./pages/Twin'), 'Twin')
const DemoCentre = page(() => import('./pages/DemoCentre'), 'DemoCentre')
const DataLab = page(() => import('./pages/datalab/Dashboard'), 'DataLab')
const LabGenerate = page(() => import('./pages/datalab/Generate'), 'Generate')
const LabScenarios = page(() => import('./pages/datalab/Scenarios'), 'Scenarios')
const LabImport = page(() => import('./pages/datalab/Import'), 'Import')
const LabTestCentre = page(() => import('./pages/datalab/TestCentre'), 'TestCentre')
const LabJudge = page(() => import('./pages/datalab/Judge'), 'Judge')
const LabDatasetPage = page(() => import('./pages/datalab/DatasetPage'), 'DatasetPage')
const Blockchain = page(() => import('./pages/Blockchain'), 'Blockchain')
const Transactions = page(() => import('./pages/Blockchain'), 'Transactions')
const Contracts = page(() => import('./pages/Blockchain'), 'Contracts')
const Organizations = page(() => import('./pages/Organizations'), 'Organizations')
const Audit = page(() => import('./pages/Audit'), 'Audit')
const Settings = page(() => import('./pages/Settings'), 'Settings')

function Splash() {
  return <div role="status" className="grid min-h-dvh place-items-center"><div className="animate-pulse"><LogoMark size={52} /><span className="sr-only">Loading</span></div></div>
}

function Protected() {
  const { user } = useAuth()
  const location = useLocation()
  if (user === undefined) return <Splash />
  if (user === null) return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
  if (user.must_change_password) return <ChangePassword />
  // A new person gets a fresh application, without anything left from the last one.
  return <Shell key={user.id} />
}

const TITLES: Record<string, string> = { '/': 'Unified cyber threat intelligence', '/login': 'Sign in' }

export function App() {
  const { pathname } = useLocation()
  useEffect(() => {
    // Pages inside the application use their own heading as the title.
    const set = () => {
      const heading = TITLES[pathname] ?? document.querySelector('main h1')?.textContent?.trim()
      document.title = heading ? `${heading} · SENTINEL CORE` : 'SENTINEL CORE'
    }
    set()
    const timer = setTimeout(set, 800)
    return () => clearTimeout(timer)
  }, [pathname])

  return (
    <Suspense fallback={<Splash />}>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<Login />} />
        <Route path="/app" element={<Protected />}>
          <Route index element={<Overview />} />
          <Route path="radar" element={<Radar />} />
          <Route path="vulnerabilities" element={<Vulnerabilities />} />
          <Route path="early-warning" element={<EarlyWarning />} />
          <Route path="analytics" element={<Analytics />} />
          <Route path="copilot" element={<Copilot />} />
          <Route path="graph" element={<Graph />} />
          <Route path="sharing" element={<Sharing />} />
          <Route path="incidents" element={<Incidents />} />
          <Route path="incidents/:id" element={<IncidentPage />} />
          <Route path="response" element={<Response />} />
          <Route path="emergency" element={<Rooms />} />
          <Route path="emergency/:id" element={<RoomPage />} />
          <Route path="evidence" element={<Evidence />} />
          <Route path="evidence/:id" element={<EvidencePage />} />
          <Route path="custody" element={<Custody />} />
          <Route path="integrity-lab" element={<IntegrityLab />} />
          <Route path="investigations" element={<Investigations />} />
          <Route path="investigations/:id" element={<InvestigationPage />} />
          <Route path="twin" element={<Twin />} />
          <Route path="demo" element={<DemoCentre />} />
          <Route path="data-lab" element={<DataLab />} />
          <Route path="data-lab/generate" element={<LabGenerate />} />
          <Route path="data-lab/scenarios" element={<LabScenarios />} />
          <Route path="data-lab/import" element={<LabImport />} />
          <Route path="data-lab/tests" element={<LabTestCentre />} />
          <Route path="data-lab/judge" element={<LabJudge />} />
          <Route path="data-lab/datasets/:id" element={<LabDatasetPage />} />
          <Route path="blockchain" element={<Blockchain />} />
          <Route path="blockchain/transactions" element={<Transactions />} />
          <Route path="blockchain/contracts" element={<Contracts />} />
          <Route path="organizations" element={<Organizations />} />
          <Route path="audit" element={<Audit />} />
          <Route path="settings" element={<Settings />} />
          <Route path="*" element={<NotFound />} />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Routes>
    </Suspense>
  )
}
