import { useState } from 'react'
import ChatInterface from './components/ChatInterface'
import './App.css'

function App() {
  const [sessionId] = useState(() => {
    // Generate or retrieve session ID from localStorage
    const stored = localStorage.getItem('os-agent-session-id')
    if (stored) return stored
    const newId = crypto.randomUUID()
    localStorage.setItem('os-agent-session-id', newId)
    return newId
  })

  return (
    <div className="app">
      <header className="app-header">
        <h1>OS Agent</h1>
        <p>Linux System Operations Agent</p>
      </header>
      <main className="app-main">
        <ChatInterface sessionId={sessionId} />
      </main>
      <footer className="app-footer">
        <p>Powered by LangGraph & FastAPI</p>
      </footer>
    </div>
  )
}

export default App
