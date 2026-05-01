import { useState, useEffect, useRef, useCallback } from 'react'
import { useAuth } from '../context/AuthContext'

export function useKenny() {
  const [data, setData] = useState(null)
  const [connected, setConnected] = useState(false)
  const ws = useRef(null)
  const reconnectTimer = useRef(null)
  const mountedRef = useRef(true)
  const { getToken, user } = useAuth()

  const getWsUrl = useCallback(() => {
    const token = getToken()
    if (!token) return null
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const host = window.location.host
    return `${protocol}//${host}/ws?token=${token}`
  }, [getToken])

  const fetchSnapshot = useCallback(async () => {
    const token = getToken()
    if (!token || !mountedRef.current) return
    try {
      const res = await fetch('/api/snapshot', {
        headers: { 'Authorization': `Bearer ${token}` }
      })
      if (res.ok && mountedRef.current) {
        const snap = await res.json()
        setData(snap)
      }
    } catch {}
  }, [getToken])

  const disconnect = useCallback(() => {
    if (reconnectTimer.current) {
      clearTimeout(reconnectTimer.current)
      reconnectTimer.current = null
    }
    if (ws.current) {
      ws.current.onopen = null
      ws.current.onmessage = null
      ws.current.onclose = null
      ws.current.onerror = null
      try { ws.current.close() } catch {}
      ws.current = null
    }
  }, [])

  const connect = useCallback(() => {
    if (!mountedRef.current) return
    disconnect()
    const url = getWsUrl()
    if (!url) return
    fetchSnapshot()
    try {
      const socket = new WebSocket(url)
      ws.current = socket
      const connectTimeout = setTimeout(() => {
        if (socket.readyState !== WebSocket.OPEN) {
          socket.onclose = null
          socket.close()
          if (mountedRef.current) {
            reconnectTimer.current = setTimeout(connect, 1000)
          }
        }
      }, 5000)
      socket.onopen = () => {
        clearTimeout(connectTimeout)
        if (!mountedRef.current) return
        setConnected(true)
      }
      socket.onmessage = (e) => {
        if (!mountedRef.current) return
        try {
          const msg = JSON.parse(e.data)
          if (msg.type === 'update' || msg.state) setData(msg)
        } catch {}
      }
      socket.onclose = () => {
        clearTimeout(connectTimeout)
        if (!mountedRef.current) return
        setConnected(false)
        ws.current = null
        if (getToken()) {
          reconnectTimer.current = setTimeout(connect, 2000)
        }
      }
      socket.onerror = () => {
        clearTimeout(connectTimeout)
      }
    } catch {
      if (mountedRef.current) {
        reconnectTimer.current = setTimeout(connect, 2000)
      }
    }
  }, [getWsUrl, getToken, disconnect, fetchSnapshot])

  useEffect(() => {
    mountedRef.current = true
    if (user) connect()
    return () => {
      mountedRef.current = false
      disconnect()
    }
  }, [user, connect, disconnect])

  useEffect(() => {
    const handleVisibility = () => {
      if (document.visibilityState === 'visible' && user && mountedRef.current) {
        if (!ws.current || ws.current.readyState !== WebSocket.OPEN) {
          connect()
        } else {
          fetchSnapshot()
        }
      }
    }
    const handleFocus = () => {
      if (user && mountedRef.current) {
        if (!ws.current || ws.current.readyState !== WebSocket.OPEN) {
          connect()
        }
      }
    }
    document.addEventListener('visibilitychange', handleVisibility)
    window.addEventListener('focus', handleFocus)
    return () => {
      document.removeEventListener('visibilitychange', handleVisibility)
      window.removeEventListener('focus', handleFocus)
    }
  }, [user, connect, fetchSnapshot])

  useEffect(() => {
    if (!user) return
    const interval = setInterval(() => {
      if (!connected && mountedRef.current) {
        fetchSnapshot()
      }
    }, 5000)
    return () => clearInterval(interval)
  }, [user, connected, fetchSnapshot])

  const send = useCallback((cmd) => {
    if (ws.current?.readyState === WebSocket.OPEN) {
      ws.current.send(JSON.stringify(cmd))
    }
  }, [])

  return { data, connected, send }
}
