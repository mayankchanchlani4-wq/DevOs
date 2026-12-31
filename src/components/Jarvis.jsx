
import { useEffect, useRef, useState } from 'react'
import './Jarvis.css'

const API = 'http://127.0.0.1:5000'

function Jarvis({ token }) {
  const [messages, setMessages] = useState([
    {
      role: 'jarvis',
      text: 'Greetings. I am JARVIS. Your DevOS AI assistant is online. How can I help you today?'
    }
  ])

  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [listening, setListening] = useState(false)
  const [voiceEnabled, setVoiceEnabled] = useState(true)
  const [voiceError, setVoiceError] = useState('')
  const [wakeEnabled, setWakeEnabled] = useState(false)
  const [wakeListening, setWakeListening] = useState(false)
  const [briefingLoading, setBriefingLoading] = useState(false)

  const recognitionRef = useRef(null)
  const wakeRecognitionRef = useRef(null)

  const voiceEnabledRef = useRef(true)
  const wakeEnabledRef = useRef(false)
  const briefingRef = useRef(false)
  const commandActiveRef = useRef(false)
  const wakeTriggeredRef = useRef(false)

  const wakeRestartTimerRef = useRef(null)

  // =========================================
  // AUTHORIZATION HEADERS
  // =========================================

  function getAuthHeaders(json = false) {
    return {
      ...(json ? { 'Content-Type': 'application/json' } : {}),
      Authorization: `Bearer ${token}`
    }
  }

  // =========================================
  // VOICE SETTINGS
  // =========================================

  useEffect(() => {
    voiceEnabledRef.current = voiceEnabled

    if (!voiceEnabled && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel()
    }
  }, [voiceEnabled])

  // =========================================
  // CLEANUP
  // =========================================

  useEffect(() => {
    return () => {
      wakeEnabledRef.current = false

      clearTimeout(wakeRestartTimerRef.current)

      if (recognitionRef.current) {
        recognitionRef.current.abort()
      }

      if (wakeRecognitionRef.current) {
        wakeRecognitionRef.current.abort()
      }

      if ('speechSynthesis' in window) {
        window.speechSynthesis.cancel()
      }
    }
  }, [])

  // =========================================
  // TAB VISIBILITY
  // =========================================

  useEffect(() => {
    function handleVisibilityChange() {
      if (document.hidden) {
        if (wakeRecognitionRef.current) {
          wakeRecognitionRef.current.abort()
        }

        setWakeListening(false)
      } else if (
        wakeEnabledRef.current &&
        !briefingRef.current &&
        !commandActiveRef.current
      ) {
        startWakeWordListening()
      }
    }

    document.addEventListener(
      'visibilitychange',
      handleVisibilityChange
    )

    return () => {
      document.removeEventListener(
        'visibilitychange',
        handleVisibilityChange
      )
    }
  }, [])

  // =========================================
  // BROWSER VOICE ENGINE
  // =========================================

  function browserSpeak(text) {
    if (
      !voiceEnabledRef.current ||
      !('speechSynthesis' in window) ||
      !text
    ) {
      return Promise.resolve()
    }

    const synth = window.speechSynthesis

    synth.cancel()

    return new Promise(resolve => {
      const utterance = new SpeechSynthesisUtterance(text)

      utterance.lang = 'en-IN'
      utterance.rate = 0.92
      utterance.pitch = 0.85
      utterance.volume = 1

      const voices = synth.getVoices()

      const preferredVoice =
        voices.find(v => v.lang.toLowerCase() === 'en-in') ||
        voices.find(v => v.lang.toLowerCase() === 'en-gb') ||
        voices.find(v => v.lang.toLowerCase().startsWith('en'))

      if (preferredVoice) {
        utterance.voice = preferredVoice
        console.log('[JARVIS] Selected voice:', preferredVoice.name)
      }

      let finished = false

      const finish = () => {
        if (finished) return
        finished = true
        resolve()
      }

      utterance.onstart = () => {
        console.log('[JARVIS] Voice started.')
      }

      utterance.onend = () => {
        console.log('[JARVIS] Speech completed.')
        finish()
      }

      utterance.onerror = event => {
        console.error('[JARVIS] Speech error:', event.error)
        finish()
      }

      synth.speak(utterance)
      synth.resume()
    })
  }

  async function speak(text) {
    if (!voiceEnabledRef.current || !text) return

    console.log('[JARVIS] Speaking response...')

    await browserSpeak(text)
  }

  // =========================================
  // WAKE WORD HELPERS
  // =========================================

  function getSpeechRecognition() {
    return (
      window.SpeechRecognition ||
      window.webkitSpeechRecognition
    )
  }

  function normalizeSpeech(text) {
    return text
      .toLowerCase()
      .replace(/[.,!?]/g, '')
      .replace(/\s+/g, ' ')
      .trim()
  }

  function containsWakePhrase(text) {
    const normalized = normalizeSpeech(text)

    return (
      normalized.includes('jarvis wake up') ||
      normalized.includes('hey jarvis wake up') ||
      normalized.includes('hello jarvis wake up')
    )
  }

  function scheduleWakeRestart() {
    clearTimeout(wakeRestartTimerRef.current)

    wakeRestartTimerRef.current = setTimeout(() => {
      if (
        wakeEnabledRef.current &&
        !briefingRef.current &&
        !commandActiveRef.current &&
        !document.hidden
      ) {
        startWakeWordListening()
      }
    }, 1200)
  }

  function stopWakeWordListening() {
    clearTimeout(wakeRestartTimerRef.current)

    if (wakeRecognitionRef.current) {
      const recognition = wakeRecognitionRef.current
      wakeRecognitionRef.current = null
      recognition.abort()
    }

    setWakeListening(false)
  }

  // =========================================
  // WAKE WORD DETECTION
  // =========================================

  function startWakeWordListening() {
    const SpeechRecognition = getSpeechRecognition()

    if (!SpeechRecognition) {
      setVoiceError(
        'Wake word recognition is not supported. Use Chrome or Edge.'
      )

      setWakeEnabled(false)
      wakeEnabledRef.current = false
      return
    }

    if (
      !wakeEnabledRef.current ||
      briefingRef.current ||
      commandActiveRef.current ||
      document.hidden ||
      wakeRecognitionRef.current
    ) {
      return
    }

    const recognition = new SpeechRecognition()

    recognition.lang = 'en-IN'
    recognition.continuous = true
    recognition.interimResults = true
    recognition.maxAlternatives = 1

    recognition.onstart = () => {
      setWakeListening(true)
      setVoiceError('')
      console.log('[JARVIS] Wake word listener active.')
    }

    recognition.onresult = event => {
      for (
        let i = event.resultIndex;
        i < event.results.length;
        i++
      ) {
        const transcript = event.results[i][0].transcript

        console.log('[JARVIS] Heard:', transcript)

        if (
          event.results[i].isFinal &&
          containsWakePhrase(transcript) &&
          !wakeTriggeredRef.current
        ) {
          wakeTriggeredRef.current = true
          briefingRef.current = true

          console.log('[JARVIS] Wake phrase detected.')

          stopWakeWordListening()
          runWakeBriefing()
          return
        }
      }
    }

    recognition.onerror = event => {
      console.error('[JARVIS] Wake recognition error:', event.error)

      if (event.error === 'not-allowed') {
        setVoiceError(
          'Microphone permission denied. Allow microphone access in Chrome.'
        )

        wakeEnabledRef.current = false
        setWakeEnabled(false)
      }
    }

    recognition.onend = () => {
      if (wakeRecognitionRef.current === recognition) {
        wakeRecognitionRef.current = null
      }

      setWakeListening(false)

      if (
        wakeEnabledRef.current &&
        !briefingRef.current &&
        !commandActiveRef.current &&
        !document.hidden
      ) {
        scheduleWakeRestart()
      }
    }

    wakeRecognitionRef.current = recognition

    try {
      recognition.start()
    } catch (error) {
      console.error('[JARVIS] Could not start wake listener:', error)

      wakeRecognitionRef.current = null
      setWakeListening(false)
      setVoiceError('Could not start wake word detection. Try again.')
    }
  }

  function toggleWakeWord() {
    if (wakeEnabledRef.current) {
      wakeEnabledRef.current = false
      setWakeEnabled(false)

      stopWakeWordListening()
      setVoiceError('')
      return
    }

    const SpeechRecognition = getSpeechRecognition()

    if (!SpeechRecognition) {
      setVoiceError(
        'Your browser does not support speech recognition. Use Chrome.'
      )
      return
    }

    wakeEnabledRef.current = true
    setWakeEnabled(true)
    setVoiceError('')

    startWakeWordListening()
  }

  // =========================================
  // WAKE BRIEFING
  // =========================================

  async function runWakeBriefing() {
    setBriefingLoading(true)
    setVoiceError('')

    const greeting =
      'Welcome back, Operator. Preparing your intelligence briefing.'

    setMessages(prev => [
      ...prev,
      {
        role: 'jarvis',
        text: greeting
      }
    ])

    try {
      await speak(greeting)

      const response = await fetch(`${API}/api/jarvis/briefing`, {
        method: 'GET',
        headers: getAuthHeaders()
      })

      const data = await response.json()

      if (!response.ok) {
        throw new Error(
          data.message || 'Unable to retrieve briefing'
        )
      }

      const reply = data.reply || 'Your briefing is ready.'

      setMessages(prev => [
        ...prev,
        {
          role: 'jarvis',
          text: reply
        }
      ])

      await speak(reply)

    } catch (error) {
      console.error('[JARVIS] Briefing error:', error)

      const errorMessage =
        `I could not prepare your briefing. ${error.message}`

      setMessages(prev => [
        ...prev,
        {
          role: 'jarvis',
          text: errorMessage
        }
      ])

      await speak(
        'Operator, I could not retrieve your intelligence briefing. Please check the DevOS backend.'
      )

    } finally {
      setBriefingLoading(false)
      briefingRef.current = false
      wakeTriggeredRef.current = false

      scheduleWakeRestart()
    }
  }

  // =========================================
  // NORMAL CHAT
  // =========================================

  async function sendMessage(e, spokenMessage = null) {
    if (e) e.preventDefault()

    const message = (spokenMessage ?? input).trim()

    if (!message || loading || briefingRef.current) return

    commandActiveRef.current = true

    stopWakeWordListening()

    setVoiceError('')

    setMessages(prev => [
      ...prev,
      { role: 'user', text: message }
    ])

    setInput('')
    setLoading(true)

    try {
      const response = await fetch(`${API}/api/jarvis/chat`, {
        method: 'POST',
        headers: getAuthHeaders(true),
        body: JSON.stringify({ message })
      })

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.message || 'JARVIS is unavailable')
      }

      const reply = data.reply || 'Request completed.'

      setMessages(prev => [
        ...prev,
        { role: 'jarvis', text: reply }
      ])

      await speak(reply)

    } catch (error) {
      const errorMessage = `Connection error: ${error.message}`

      setMessages(prev => [
        ...prev,
        {
          role: 'jarvis',
          text: errorMessage
        }
      ])

      await speak(
        'I am unable to connect to the DevOS backend.'
      )

    } finally {
      setLoading(false)
      commandActiveRef.current = false

      if (wakeEnabledRef.current) {
        scheduleWakeRestart()
      }
    }
  }

  // =========================================
  // MANUAL VOICE COMMAND
  // =========================================

  function startListening() {
    const SpeechRecognition = getSpeechRecognition()

    if (!SpeechRecognition) {
      setVoiceError(
        'Speech recognition is not supported in this browser. Try Chrome.'
      )
      return
    }

    if (loading || briefingRef.current) {
      setVoiceError('Please wait for my current response.')
      return
    }

    stopWakeWordListening()
    clearTimeout(wakeRestartTimerRef.current)

    commandActiveRef.current = true

    if (recognitionRef.current) {
      recognitionRef.current.abort()
    }

    if ('speechSynthesis' in window) {
      window.speechSynthesis.cancel()
    }

    const recognition = new SpeechRecognition()

    recognition.lang = 'en-IN'
    recognition.continuous = false
    recognition.interimResults = false
    recognition.maxAlternatives = 1

    recognition.onstart = () => {
      setListening(true)
      setVoiceError('')
    }

    recognition.onresult = event => {
      const transcript = event.results[0][0].transcript.trim()

      if (transcript) {
        setInput(transcript)
        sendMessage(null, transcript)
      }
    }

    recognition.onerror = event => {
      if (event.error === 'not-allowed') {
        setVoiceError(
          'Microphone permission denied. Allow microphone access in your browser.'
        )
      } else if (
        event.error !== 'no-speech' &&
        event.error !== 'aborted'
      ) {
        setVoiceError(`Voice recognition error: ${event.error}`)
      }
    }

    recognition.onend = () => {
      setListening(false)
      recognitionRef.current = null

      if (!loading && !briefingRef.current) {
        commandActiveRef.current = false

        if (wakeEnabledRef.current) {
          scheduleWakeRestart()
        }
      }
    }

    recognitionRef.current = recognition

    try {
      recognition.start()
    } catch {
      recognitionRef.current = null
      commandActiveRef.current = false
      setListening(false)

      setVoiceError('Could not start the microphone. Please try again.')

      if (wakeEnabledRef.current) {
        scheduleWakeRestart()
      }
    }
  }

  function stopListening() {
    if (recognitionRef.current) {
      recognitionRef.current.stop()
    }

    setListening(false)
  }

  // =========================================
  // UI
  // =========================================

  return (
    <section className="jarvis-panel">

      <div className="jarvis-header">
        <div>
          <div className="jarvis-title">
            <span className="jarvis-indicator"></span>
            <h2>J.A.R.V.I.S</h2>
          </div>

          <p>Personal AI Intelligence System</p>
        </div>

        <span className="jarvis-status">
          {briefingLoading
            ? 'BRIEFING'
            : listening
              ? 'LISTENING'
              : wakeListening
                ? 'WAKE MODE'
                : loading
                  ? 'PROCESSING'
                  : 'AI ONLINE'}
        </span>
      </div>

      {/* WAKE WORD CONTROL */}

      <div className="jarvis-wake-section">

        <button
          type="button"
          className={`jarvis-wake-toggle ${wakeEnabled ? 'enabled' : ''}`}
          onClick={toggleWakeWord}
          disabled={briefingLoading}
        >
          {wakeEnabled ? '🟢 DISABLE WAKE WORD' : '🎙 ENABLE WAKE WORD'}
        </button>

        <p>
          {wakeListening
            ? 'Listening for "Jarvis, wake up"...'
            : wakeEnabled
              ? 'Wake mode enabled. Waiting for activation phrase.'
              : 'Enable wake mode to activate JARVIS using your voice.'}
        </p>

      </div>

      <div className="jarvis-voice-center">

        <button
          type="button"
          className={`jarvis-mic-button ${listening ? 'listening' : ''}`}
          onClick={listening ? stopListening : startListening}
          disabled={loading || briefingLoading}
          title={listening ? 'Stop listening' : 'Speak to JARVIS'}
        >
          <span className="mic-icon">
            {listening ? '■' : '🎙'}
          </span>
        </button>

        <div className="jarvis-voice-info">
          <strong>
            {listening
              ? 'Listening to your command...'
              : briefingLoading
                ? 'Preparing your briefing...'
                : loading
                  ? 'Processing your request...'
                  : 'Voice Command'}
          </strong>

          <span>
            {listening
              ? 'Speak clearly. I am listening.'
              : 'Tap the microphone to speak to JARVIS.'}
          </span>
        </div>

        <button
          type="button"
          className={`jarvis-voice-toggle ${voiceEnabled ? 'enabled' : ''}`}
          onClick={() => setVoiceEnabled(prev => !prev)}
          title={voiceEnabled ? 'Mute JARVIS' : 'Enable JARVIS voice'}
        >
          {voiceEnabled ? '🔊' : '🔇'}
          <span>{voiceEnabled ? 'VOICE ON' : 'VOICE OFF'}</span>
        </button>

      </div>

      {voiceError && (
        <div className="jarvis-voice-error">
          {voiceError}
        </div>
      )}

      <div className="jarvis-messages">

        {messages.map((message, index) => (
          <div
            key={index}
            className={`jarvis-message ${message.role}`}
          >
            <span className="message-label">
              {message.role === 'user' ? 'YOU' : 'JARVIS'}
            </span>

            <p>{message.text}</p>
          </div>
        ))}

        {(loading || briefingLoading) && (
          <div className="jarvis-message jarvis">
            <span className="message-label">JARVIS</span>
            <p className="typing">
              {briefingLoading
                ? 'Preparing intelligence briefing...'
                : 'Processing your request...'}
            </p>
          </div>
        )}

      </div>

      <form
        className="jarvis-input-area"
        onSubmit={sendMessage}
      >
        <input
          type="text"
          value={input}
          onChange={e => setInput(e.target.value)}
          placeholder="Ask JARVIS anything..."
          disabled={loading || briefingLoading}
        />

        <button
          type="submit"
          disabled={loading || briefingLoading || !input.trim()}
        >
          {loading ? '...' : 'SEND ↗'}
        </button>
      </form>

    </section>
  )
}

export default Jarvis
