import { useEffect, useState } from 'react'
import { BrowserRouter, NavLink, Route, Routes } from 'react-router-dom'
import { api } from './api'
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
        <strong>Trailback</strong>
        <nav>
          <NavLink to="/" end>Requests</NavLink>
        </nav>
        <span className="muted">{user}</span>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<RequestsList />} />
          <Route path="/requests/:id" element={<RequestScreen />} />
        </Routes>
      </main>
    </BrowserRouter>
  )
}
