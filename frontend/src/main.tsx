import { Lab } from './pages/Lab'
import { Demo } from './pages/Demo'
import { Chat } from './pages/Chat'
import { Contact } from './pages/Contact'
import { Capture } from './pages/Capture'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createHashRouter, RouterProvider } from 'react-router-dom'
import { Layout } from './components/Layout'
import './index.css'
import { SessionProvider } from './lib/session'
import { AdminRates } from './pages/AdminRates'
import { AdminRules } from './pages/AdminRules'
import { Approvals } from './pages/Approvals'
import { Audit } from './pages/Audit'
import { Configure } from './pages/Configure'
import { Insights } from './pages/Insights'
import { Quotes } from './pages/Quotes'

const qc = new QueryClient({ defaultOptions: { queries: { staleTime: 15_000, refetchOnWindowFocus: false, retry: 1 } } })

const router = createHashRouter([
  { path: '/contact', element: <Contact /> },
  { path: '/chat', element: <Chat /> },
  {
    element: <Layout />,
    children: [
      { path: '/lab/:panel?', element: <Lab /> },
      { path: '/demo', element: <Demo /> },
      { path: '/capture', element: <Capture /> },
      { path: '/', element: <Configure /> },
      { path: '/quotes/:id', element: <Configure /> },
      { path: '/quotes', element: <Quotes /> },
      { path: '/admin/rates', element: <AdminRates /> },
      { path: '/admin/rules', element: <AdminRules /> },
      { path: '/approvals', element: <Approvals /> },
      { path: '/approvals/quote/:qid', element: <Approvals /> },
      { path: '/approvals/:kind/:version', element: <Approvals /> },
      { path: '/insights', element: <Insights /> },
      { path: '/audit', element: <Audit /> },
    ],
  },
])

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={qc}>
      <SessionProvider>
        <RouterProvider router={router} />
      </SessionProvider>
    </QueryClientProvider>
  </StrictMode>,
)
