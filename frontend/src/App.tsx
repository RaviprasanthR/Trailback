import { useEffect, useState } from 'react'
import { BrowserRouter, Navigate, NavLink, Outlet, Route, Routes } from 'react-router-dom'
import { api } from './api'
import PolicyReview from './PolicyReview'
import PytPolicy from './PytPolicy'
import Suppliers from './Suppliers'
import Refunds from './Refunds'
import RequestScreen from './RequestScreen'
import RequestsList from './RequestsList'

export default function App() {
  const [user, setUser] = useState('')
  useEffect(() => {
    api<{ user: string }>('/config').then((c) => setUser(c.user), () => {})
  }, [])

  return (
    <BrowserRouter>
      <header className="top">
        <strong className="brand">Trailback</strong>
        <nav>
          <NavLink to="/" end>Requests</NavLink>
          <NavLink to="/refunds">Refunds</NavLink>
          <NavLink to="/policies">Policies</NavLink>
        </nav>
        <span className="muted">{user}</span>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<RequestsList />} />
          <Route path="/requests/:id" element={<RequestScreen />} />
          <Route path="/refunds" element={<Refunds />} />
          <Route path="/policies" element={<PolicyTabs />}>
            <Route index element={<Navigate to="suppliers" replace />} />
            <Route path="suppliers" element={<Suppliers />} />
            <Route path="pyt" element={<PytPolicy />} />
          </Route>
          <Route path="/policies/:id" element={<PolicyReview />} />
        </Routes>
      </main>
    </BrowserRouter>
  )
}

function PolicyTabs() {
  return (
    <>
      <nav className="tabs" aria-label="Policies">
        <NavLink to="/policies/suppliers">Suppliers</NavLink>
        <NavLink to="/policies/pyt">PYT</NavLink>
      </nav>
      <Outlet />
    </>
  )
}
