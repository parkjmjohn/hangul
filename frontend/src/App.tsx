import { BrowserRouter, Link, Route, Routes } from 'react-router-dom'
import Library from './pages/Library'
import Reader from './pages/Reader'

export default function App() {
  return (
    <BrowserRouter>
      <header className="topbar">
        <Link to="/" className="brand">한글</Link>
      </header>
      <Routes>
        <Route path="/" element={<Library />} />
        <Route path="/read/:id" element={<Reader />} />
        <Route path="*" element={<main><p>Page not found. <Link to="/">Back to library</Link></p></main>} />
      </Routes>
    </BrowserRouter>
  )
}
