import { useState, useRef, useEffect } from 'react'
import './ChatInterface.css'

// Types for API responses
interface Message {
  id: string
  role: 'user' | 'assistant' | 'system'
  content: string
  timestamp: Date
  intent?: string
  riskLevel?: string
  confirmationRequired?: boolean
  toolResults?: ToolResult[]
}

interface ToolResult {
  tool_name: string
  command: string
  success: boolean
  exit_code: number
  stdout: string
  stderr: string
  duration_ms: number
}

interface ChatResponse {
  response: string
  intent?: string
  risk_level: string
  confirmation_required: boolean
  tool_results?: ToolResult[]
  session_id: string
  audit_log_id?: string
}

interface Props {
  sessionId: string
}

export default function ChatInterface({ sessionId }: Props) {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [isRecording, setIsRecording] = useState(false)
  const [isWebSocketConnected, setIsWebSocketConnected] = useState(false)
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const wsRef = useRef<WebSocket | null>(null)
  const mediaRecorderRef = useRef<MediaRecorder | null>(null)
  const audioChunksRef = useRef<Blob[]>([])  // Store audio chunks across recordings

  // Auto-scroll to bottom
  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  useEffect(() => {
    scrollToBottom()
  }, [messages])

  // WebSocket connection
  useEffect(() => {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const wsUrl = `${protocol}//${window.location.host}/ws/chat`

    wsRef.current = new WebSocket(wsUrl)

    wsRef.current.onopen = () => {
      setIsWebSocketConnected(true)
      console.log('WebSocket connected')
    }

    wsRef.current.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data)
        handleWebSocketMessage(data)
      } catch (error) {
        console.error('Failed to parse WebSocket message:', error)
      }
    }

    wsRef.current.onclose = () => {
      setIsWebSocketConnected(false)
      console.log('WebSocket disconnected')
    }

    wsRef.current.onerror = (error) => {
      console.error('WebSocket error:', error)
      setIsWebSocketConnected(false)
    }

    return () => {
      wsRef.current?.close()
      // Clean up MediaRecorder
      if (mediaRecorderRef.current && mediaRecorderRef.current.state === 'recording') {
        mediaRecorderRef.current.stop()
      }
      mediaRecorderRef.current = null
      audioChunksRef.current = []
    }
  }, [])

  const handleWebSocketMessage = (data: any) => {
    if (data.type === 'ack') {
      // Acknowledgment received
      return
    }

    if (data.type === 'response') {
      // Final response received
      const assistantMessage: Message = {
        id: crypto.randomUUID(),
        role: 'assistant',
        content: data.response || 'No response',
        timestamp: new Date(),
        intent: data.intent,
        riskLevel: data.risk_level,
        confirmationRequired: data.confirmation_required,
        toolResults: data.tool_results,
      }
      setMessages((prev) => [...prev, assistantMessage])
      setIsLoading(false)
    }

    if (data.type === 'error') {
      const errorMessage: Message = {
        id: crypto.randomUUID(),
        role: 'system',
        content: `Error: ${data.error}`,
        timestamp: new Date(),
      }
      setMessages((prev) => [...prev, errorMessage])
      setIsLoading(false)
    }
  }

  const sendMessage = async () => {
    if (!input.trim() || isLoading) return

    const userMessage: Message = {
      id: crypto.randomUUID(),
      role: 'user',
      content: input,
      timestamp: new Date(),
    }

    setMessages((prev) => [...prev, userMessage])
    setInput('')
    setIsLoading(true)

    // Try WebSocket first
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(
        JSON.stringify({
          message: input,
          session_id: sessionId,
        })
      )
    } else {
      // Fallback to HTTP
      try {
        const response = await fetch('/api/v1/chat', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            message: input,
            session_id: sessionId,
          }),
        })

        if (!response.ok) {
          throw new Error(`HTTP error! status: ${response.status}`)
        }

        const data: ChatResponse = await response.json()

        const assistantMessage: Message = {
          id: crypto.randomUUID(),
          role: 'assistant',
          content: data.response,
          timestamp: new Date(),
          intent: data.intent,
          riskLevel: data.risk_level,
          confirmationRequired: data.confirmation_required,
          toolResults: data.tool_results,
        }

        setMessages((prev) => [...prev, assistantMessage])
      } catch (error) {
        const errorMessage: Message = {
          id: crypto.randomUUID(),
          role: 'system',
          content: `Failed to send message: ${error instanceof Error ? error.message : 'Unknown error'}`,
          timestamp: new Date(),
        }
        setMessages((prev) => [...prev, errorMessage])
      } finally {
        setIsLoading(false)
      }
    }
  }

  const startVoiceRecording = async () => {
    try {
      // Stop any existing recording
      if (mediaRecorderRef.current && mediaRecorderRef.current.state === 'recording') {
        mediaRecorderRef.current.stop()
      }

      // Clear any previous chunks
      audioChunksRef.current = []

      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })

      // Store for cleanup
      const currentStream = stream

      // Try to use a format supported by Baidu API directly
      let mimeType = 'audio/webm;codecs=opus'
      let fileExtension = 'webm'

      // Check browser support for different formats
      const types = [
        'audio/webm;codecs=opus',
        'audio/webm',
        'audio/ogg;codecs=opus',
        'audio/mp4',
        'audio/mpeg',
      ]

      for (const type of types) {
        if (MediaRecorder.isTypeSupported(type)) {
          mimeType = type
          if (type.includes('mp4') || type.includes('mpeg')) {
            fileExtension = 'mp3'
          } else if (type.includes('ogg')) {
            fileExtension = 'ogg'
          } else {
            fileExtension = 'webm'
          }
          break
        }
      }

      console.log(`Using MIME type: ${mimeType}`)

      mediaRecorderRef.current = new MediaRecorder(stream, { mimeType })

      mediaRecorderRef.current.ondataavailable = (event) => {
        if (event.data && event.data.size > 0) {
          audioChunksRef.current.push(event.data)
          console.log(`Received audio chunk: ${event.data.size} bytes, total: ${audioChunksRef.current.length} chunks`)
        }
      }

      mediaRecorderRef.current.onstop = async () => {
        const chunks = audioChunksRef.current
        console.log(`Recording stopped. Total chunks: ${chunks.length}`)

        // Give MediaRecorder time to finalize
        await new Promise(resolve => setTimeout(resolve, 300))

        const audioBlob = new Blob(chunks, { type: mimeType })
        console.log(`Final blob size: ${audioBlob.size} bytes, type: ${audioBlob.type}`)

        // Clear chunks for next recording
        audioChunksRef.current = []

        if (audioBlob.size < 2000) {
          console.error('Audio blob too small!')
          alert('录音数据太小，请重新录音并说话至少 2-3 秒。')
          currentStream.getTracks().forEach((track) => track.stop())
          setIsRecording(false)
          return
        }

        await transcribeAudio(audioBlob, fileExtension)
        currentStream.getTracks().forEach((track) => track.stop())
      }

      // Start without timeslice - let browser decide when to deliver chunks
      mediaRecorderRef.current.start()
      setIsRecording(true)
    } catch (error) {
      console.error('Failed to access microphone:', error)
      alert('无法访问麦克风，请检查权限。')
    }
  }

  const stopVoiceRecording = () => {
    if (mediaRecorderRef.current && isRecording) {
      mediaRecorderRef.current.stop()
      setIsRecording(false)
    }
  }

  const transcribeAudio = async (audioBlob: Blob, fileExtension: string = 'webm') => {
    try {
      const formData = new FormData()
      formData.append('audio_data', audioBlob, `audio.${fileExtension}`)
      formData.append('language', 'en')  // Temporary: use English for speech recognition

      const response = await fetch('/api/v1/voice/transcribe', {
        method: 'POST',
        body: formData,
      })

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`)
      }

      const data = await response.json()
      setInput(data.text || '')
    } catch (error) {
      console.error('Transcription failed:', error)
      alert('Voice transcription failed. Please try again.')
    }
  }

  const getRiskLevelColor = (level?: string) => {
    switch (level?.toLowerCase()) {
      case 'safe':
        return 'var(--risk-safe, #22c55e)'
      case 'low':
        return 'var(--risk-low, #3b82f6)'
      case 'medium':
        return 'var(--risk-medium, #eab308)'
      case 'high':
        return 'var(--risk-high, #f97316)'
      case 'critical':
        return 'var(--risk-critical, #ef4444)'
      default:
        return 'var(--risk-unknown, #6b7280)'
    }
  }

  return (
    <div className="chat-interface">
      <div className="chat-messages">
        {messages.length === 0 && (
          <div className="welcome-message">
            <h2>Welcome to OS Agent</h2>
            <p>Ask me to help manage your Linux servers. I can help with:</p>
            <ul>
              <li>Checking disk usage and system resources</li>
              <li>Searching for files and directories</li>
              <li>Monitoring processes and ports</li>
              <li>Managing user accounts</li>
              <li>Detecting system environment</li>
            </ul>
            <p>Type your request below or use the voice input button.</p>
          </div>
        )}

        {messages.map((message) => (
          <div
            key={message.id}
            className={`message message-${message.role}`}
          >
            <div className="message-content">
              {message.role === 'user' && (
                <div className="message-avatar">You</div>
              )}
              {message.role === 'assistant' && (
                <div className="message-avatar">Agent</div>
              )}
              <div className="message-text">{message.content}</div>

              {(message.intent || message.riskLevel) && (
                <div className="message-metadata">
                  {message.intent && (
                    <span className="metadata-item">
                      Intent: {message.intent}
                    </span>
                  )}
                  {message.riskLevel && (
                    <span
                      className="metadata-item"
                      style={{ color: getRiskLevelColor(message.riskLevel) }}
                    >
                      Risk: {message.riskLevel}
                    </span>
                  )}
                  {message.confirmationRequired && (
                    <span className="metadata-item warning">
                      Confirmation Required
                    </span>
                  )}
                </div>
              )}

              {message.toolResults && message.toolResults.length > 0 && (
                <div className="tool-results">
                  {message.toolResults.map((result, idx) => (
                    <details key={idx} className="tool-result">
                      <summary>
                        {result.tool_name}: {result.success ? '✓' : '✗'} (
                        {result.exit_code})
                      </summary>
                      <div className="tool-result-details">
                        <p>
                          <strong>Command:</strong> {result.command}
                        </p>
                        {result.stdout && (
                          <p>
                            <strong>Output:</strong>
                            <pre>{result.stdout}</pre>
                          </p>
                        )}
                        {result.stderr && (
                          <p>
                            <strong>Error:</strong>
                            <pre className="error">{result.stderr}</pre>
                          </p>
                        )}
                        <p>
                          <strong>Duration:</strong> {result.duration_ms}ms
                        </p>
                      </div>
                    </details>
                  ))}
                </div>
              )}
            </div>
            <div className="message-timestamp">
              {message.timestamp.toLocaleTimeString()}
            </div>
          </div>
        ))}

        {isLoading && (
          <div className="message message-assistant">
            <div className="message-content">
              <div className="message-avatar">Agent</div>
              <div className="message-text loading">
                <span>.</span>
                <span>.</span>
                <span>.</span>
              </div>
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      <div className="chat-input-area">
        <div className="connection-status">
          <span
            className={`status-indicator ${isWebSocketConnected ? 'connected' : 'disconnected'}`}
          >
            {isWebSocketConnected ? '●' : '○'}
          </span>
          <span className="status-text">
            {isWebSocketConnected ? 'Real-time' : 'HTTP'}
          </span>
        </div>

        <div className="input-wrapper">
          <button
            className={`voice-button ${isRecording ? 'recording' : ''}`}
            onMouseDown={startVoiceRecording}
            onMouseUp={stopVoiceRecording}
            onTouchStart={startVoiceRecording}
            onTouchEnd={stopVoiceRecording}
            type="button"
            title="Hold to record voice"
          >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              width="20"
              height="20"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z" />
              <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
              <line x1="12" y1="19" x2="12" y2="23" />
              <line x1="8" y1="23" x2="16" y2="23" />
            </svg>
          </button>

          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault()
                sendMessage()
              }
            }}
            placeholder="Ask the agent to help with your server..."
            className="chat-input"
            disabled={isLoading}
          />

          <button
            onClick={sendMessage}
            disabled={isLoading || !input.trim()}
            className="send-button"
            type="button"
          >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              width="20"
              height="20"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <line x1="22" y1="2" x2="11" y2="13" />
              <polygon points="22 2 15 22 11 13 2 9 22 2" />
            </svg>
          </button>
        </div>
      </div>
    </div>
  )
}
