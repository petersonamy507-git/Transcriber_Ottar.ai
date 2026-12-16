import { useCallback, useEffect, useRef, useState } from 'react'
import {
  checkHealth,
  getLog,
  getStatus,
  login,
  setUnauthorizedHandler,
  startProcessing,
  stopProcessing,
} from '../api/backend'

const POLL_INTERVAL_MS = 1500

export function useBackend() {
  const [connected, setConnected] = useState<boolean | null>(null)
  const [running, setRunning] = useState(false)
  const [logText, setLogText] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [actionMessage, setActionMessage] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [needsLogin, setNeedsLogin] = useState(false)
  const pollRef = useRef<number | null>(null)

  const refreshHealth = useCallback(async () => {
    const { data, error: healthError } = await checkHealth()
    setConnected(Boolean(data?.status === 'ok' && !healthError))
    if (healthError) setError(healthError)
    return Boolean(data?.status === 'ok' && !healthError)
  }, [])

  const refreshStatusAndLog = useCallback(async () => {
    const [statusResult, logResult] = await Promise.all([getStatus(), getLog()])

    if (statusResult.data) {
      setRunning(statusResult.data.running)
    }

    if (logResult.data) {
      setLogText(logResult.data.text || '(No output yet)')
    } else if (logResult.error) {
      setError(logResult.error)
    }

    return statusResult.data?.running ?? false
  }, [])

  const startPolling = useCallback(() => {
    if (pollRef.current !== null) return

    pollRef.current = window.setInterval(async () => {
      const isRunning = await refreshStatusAndLog()
      if (!isRunning && pollRef.current !== null) {
        window.clearInterval(pollRef.current)
        pollRef.current = null
      }
    }, POLL_INTERVAL_MS)
  }, [refreshStatusAndLog])

  const stopPolling = useCallback(() => {
    if (pollRef.current !== null) {
      window.clearInterval(pollRef.current)
      pollRef.current = null
    }
  }, [])

  const handleStart = useCallback(async () => {
    setLoading(true)
    setError(null)
    setActionMessage(null)

    const { data, error: startError } = await startProcessing()

    if (startError) {
      setError(startError)
    } else if (data?.ok) {
      setRunning(true)
      setActionMessage('Started')
      await refreshStatusAndLog()
      startPolling()
    } else {
      setError(data?.message ?? 'Start failed')
    }

    setLoading(false)
  }, [refreshStatusAndLog, startPolling])

  const handleStop = useCallback(async () => {
    setLoading(true)
    setError(null)
    setActionMessage(null)

    const { error: stopError } = await stopProcessing()

    if (stopError) {
      setError(stopError)
    } else {
      setRunning(false)
      setActionMessage('Stop requested')
      await refreshStatusAndLog()
    }

    stopPolling()
    setLoading(false)
  }, [refreshStatusAndLog, stopPolling])

  const handleLogin = useCallback(
    async (username: string, password: string) => {
      const { data } = await login(username, password)
      if (!data) return false
      setNeedsLogin(false)
      setError(null)
      if (await refreshStatusAndLog()) startPolling()
      return true
    },
    [refreshStatusAndLog, startPolling],
  )

  useEffect(() => {
    // With login on, the first protected request returns 401 and shows the form
    setUnauthorizedHandler(() => {
      stopPolling()
      setNeedsLogin(true)
    })

    void (async () => {
      await refreshHealth()
      const isRunning = await refreshStatusAndLog()
      if (isRunning) startPolling()
    })()

    return () => stopPolling()
  }, [refreshHealth, refreshStatusAndLog, startPolling, stopPolling])

  return {
    connected,
    running,
    logText,
    error,
    actionMessage,
    loading,
    needsLogin,
    handleLogin,
    handleStart,
    handleStop,
    refreshHealth,
    refreshStatusAndLog,
  }
}
