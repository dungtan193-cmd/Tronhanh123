import { useEffect, useRef, useState } from 'react'
import usePollingResource from './usePollingResource'
import './RoomNotifications.css'

const API = 'http://localhost:8000/api/room-notifications'
const DATE = new Intl.DateTimeFormat('vi-VN', { dateStyle: 'short', timeStyle: 'short' })

async function requestNotifications(path, { body, signal } = {}) {
  const response = await fetch(`${API}${path}`, {
    method: body ? 'POST' : 'GET',
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
    credentials: 'include',
    cache: 'no-store',
    signal,
  })
  if (!response.ok) throw new Error('Không thể cập nhật thông báo. Vui lòng thử lại.')
  return response.json()
}

export default function RoomNotifications({ onPending, onApproved }) {
  const [open, setOpen] = useState(false)
  const [marking, setMarking] = useState(false)
  const [readError, setReadError] = useState('')
  const container = useRef(null)
  const button = useRef(null)
  const { data, error, reload } = usePollingResource('', requestNotifications)

  useEffect(() => {
    if (!open) return
    function closeOutside(event) {
      if (!container.current?.contains(event.target)) setOpen(false)
    }
    document.addEventListener('pointerdown', closeOutside)
    return () => document.removeEventListener('pointerdown', closeOutside)
  }, [open])

  async function markRead(id) {
    setReadError('')
    try {
      await requestNotifications('/read', { body: id ? { id } : {} })
      reload()
    } catch (failure) {
      setReadError(failure.message)
    }
  }

  function openNotification(item) {
    if (!item.read_at) markRead(item.id)
    setOpen(false)
    if (item.kind === 'room_pending') onPending()
    else onApproved()
  }

  const unread = data?.unread ?? 0

  return (
    <div className="room-notifications" ref={container} onKeyDown={event => {
      if (event.key === 'Escape' && open) {
        setOpen(false)
        button.current?.focus()
      }
    }}>
      <button className="header-icon-button" ref={button} type="button" aria-expanded={open}
        aria-label={unread > 0 ? `Thông báo, ${unread} chưa đọc` : 'Thông báo'}
        aria-controls={open ? 'room-notification-panel' : undefined} onClick={() => setOpen(value => !value)}>
        <span aria-hidden="true">🔔</span>
        {unread > 0 && <span className="header-icon-badge" aria-hidden="true">{unread}</span>}
      </button>
      {open && (
        <section className="room-notification-panel" id="room-notification-panel" aria-labelledby="room-notification-title">
          <header>
            <h2 id="room-notification-title">Thông báo</h2>
            {unread > 0 && (
              <button type="button" disabled={marking} onClick={async () => {
                setMarking(true)
                await markRead()
                setMarking(false)
              }}>Đánh dấu tất cả đã đọc</button>
            )}
          </header>
          {(readError || error) && <p role="alert">{readError || error}</p>}
          {!data && !error && <p role="status">Đang tải thông báo…</p>}
          {data?.items.length === 0 && <p>Chưa có thông báo.</p>}
          {data?.items.length > 0 && (
            <ul>
              {data.items.map(item => (
                <li key={item.id}>
                  <button type="button" data-unread={!item.read_at} onClick={() => openNotification(item)}>
                    <strong>{item.kind === 'room_pending' ? 'Có tin đăng cần duyệt' : 'Tin đăng của bạn đã được duyệt'}</strong>
                    <span>{item.room_title}</span>
                    <time dateTime={item.created_at}>{DATE.format(new Date(item.created_at))}</time>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  )
}
