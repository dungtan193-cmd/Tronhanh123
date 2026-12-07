import { useCallback, useEffect, useRef, useState } from 'react'
import usePollingResource from './usePollingResource'
import './SupportChat.css'

const CHAT_API = 'http://localhost:8000/api/support-chat'
const TIME = new Intl.DateTimeFormat('vi-VN', { hour: '2-digit', minute: '2-digit' })

async function requestChat(path, { body, signal } = {}) {
  const response = await fetch(`${CHAT_API}${path}`, {
    method: body ? 'POST' : 'GET',
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
    credentials: 'include',
    cache: 'no-store',
    signal,
  })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    const detail = typeof data.detail === 'string' ? data.detail : data.detail?.[0]?.msg
    throw new Error(detail?.replace('Value error, ', '') || 'Chat đang tạm gián đoạn. Vui lòng thử lại.')
  }
  return data
}

function useChatFeed(path) {
  return usePollingResource(path, requestChat)
}

function ChatMessages({ messages, self, readPath, onRead }) {
  const log = useRef(null)
  const lastId = messages.at(-1)?.id

  useEffect(() => {
    const list = log.current
    list.scrollTop = list.scrollHeight
  }, [lastId])

  useEffect(() => {
    if (!lastId) return
    const controller = new AbortController()
    let marked = false

    async function markRead() {
      if (marked || document.hidden) return
      try {
        await requestChat(readPath, { body: { message_id: lastId }, signal: controller.signal })
        marked = true
        if (!controller.signal.aborted) onRead?.()
      } catch {
        // Giữ số chưa đọc nếu lần cập nhật này gặp lỗi mạng.
      }
    }

    markRead()
    document.addEventListener('visibilitychange', markRead)
    return () => {
      controller.abort()
      document.removeEventListener('visibilitychange', markRead)
    }
  }, [lastId, readPath, onRead])

  return (
    <ol className="support-chat-messages" ref={log} role="log" aria-label="Tin nhắn" aria-live="polite">
      {messages.length === 0 && <li className="support-chat-empty">Chưa có tin nhắn. Hãy gửi lời nhắn đầu tiên.</li>}
      {messages.map(message => (
        <li key={message.id} className={message.sender === self ? 'support-chat-own' : undefined}>
          <span className="support-chat-author">{message.sender === 'support' ? 'Hỗ trợ Tronhanh123' : self === 'visitor' ? 'Bạn' : 'Khách'}</span>
          <p>{message.body}</p>
          <time dateTime={message.created_at}>{TIME.format(new Date(message.created_at))}</time>
        </li>
      ))}
    </ol>
  )
}

function ChatComposer({ path, onSent, label }) {
  const [message, setMessage] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')

  async function send(event) {
    event.preventDefault()
    const body = message.trim()
    if (!body || sending) return
    setSending(true)
    setError('')
    try {
      await requestChat(path, { body: { body } })
      setMessage('')
      onSent()
    } catch (failure) {
      setError(failure.message)
    } finally {
      setSending(false)
    }
  }

  return (
    <form className="support-chat-composer" onSubmit={send}>
      {error && <p role="alert" className="support-chat-error">{error}</p>}
      <div>
        <textarea aria-label={label} placeholder={label} rows={2} maxLength={2000} required value={message}
          disabled={sending} onChange={event => setMessage(event.target.value)} />
        <button className="support-chat-primary" type="submit" disabled={sending || !message.trim()}>
          {sending ? 'Đang gửi…' : 'Gửi'}
        </button>
      </div>
    </form>
  )
}

function ChatContactForm({ contact, onStarted, onClose }) {
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')

  async function start(event) {
    event.preventDefault()
    if (sending) return
    const contact = Object.fromEntries(new FormData(event.currentTarget))
    setSending(true)
    setError('')
    try {
      await requestChat('/start', { body: contact })
      onStarted()
    } catch (failure) {
      setError(failure.message)
    } finally {
      setSending(false)
    }
  }

  return (
    <form className="support-chat-contact" onSubmit={start}>
      <p>Nhập thông tin liên hệ để bắt đầu trò chuyện với đội hỗ trợ.</p>
      <label>Tên đầy đủ <span>*</span><input name="name" autoComplete="name" placeholder="Nhập tên đầy đủ" defaultValue={contact?.name ?? ''} required minLength={2} maxLength={100} /></label>
      <label>Số điện thoại <span>*</span><input name="phone" type="tel" autoComplete="tel" placeholder="Nhập số điện thoại" defaultValue={contact?.phone ?? ''} required maxLength={25} /></label>
      <label>Email <small>(không bắt buộc)</small><input name="email" type="email" autoComplete="email" placeholder="Nhập email" defaultValue={contact?.email ?? ''} maxLength={254} /></label>
      {error && <p role="alert" className="support-chat-error">{error}</p>}
      <div className="support-chat-actions">
        <button type="submit" className="support-chat-primary" disabled={sending}>{sending ? 'Đang mở chat…' : 'Bắt đầu chat'}</button>
        <button type="button" className="support-chat-secondary" onClick={onClose}>Hủy</button>
      </div>
    </form>
  )
}

function RecoverChat({ onRecovered }) {
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')

  async function recover(event) {
    event.preventDefault()
    if (sending) return
    const details = Object.fromEntries(new FormData(event.currentTarget))
    setSending(true)
    setError('')
    try {
      await requestChat('/recover', { body: details })
      onRecovered()
    } catch (failure) {
      setError(failure.message)
    } finally {
      setSending(false)
    }
  }

  return (
    <details className="support-chat-recovery">
      <summary>Khôi phục chat cũ</summary>
      <form className="support-chat-contact" onSubmit={recover}>
        <p>Nhập số điện thoại và email bạn đã dùng trong cuộc chat trước.</p>
        <label>Số điện thoại cũ<input name="phone" type="tel" autoComplete="tel" required maxLength={25} /></label>
        <label>Email cũ <small>(nếu đã nhập)</small><input name="email" type="email" autoComplete="email" maxLength={254} /></label>
        {error && <p role="alert" className="support-chat-error">{error}</p>}
        <div><button className="support-chat-primary" type="submit" disabled={sending}>{sending ? 'Đang khôi phục…' : 'Khôi phục'}</button></div>
      </form>
    </details>
  )
}

export default function SupportChat({ open, onOpen, onClose, signedIn, isAdmin }) {
  const launcher = useRef(null)
  const title = useRef(null)
  const { data, error, reload } = useChatFeed(open && !isAdmin ? '/messages' : null)
  const unread = useChatFeed(signedIn ? '/unread' : null)
  const unreadCount = unread.data?.unread ?? 0
  const launcherLabel = open ? 'Thu gọn' : 'Chat hỗ trợ'

  useEffect(() => {
    if (open) title.current?.focus()
  }, [open])

  function close() {
    onClose()
    launcher.current?.focus()
  }

  return (
    <aside className={`support-chat-widget${isAdmin ? ' support-chat-widget--admin' : ''}`} aria-label="Chat hỗ trợ Tronhanh123">
      {open && (
        <section className="support-chat-panel" id="support-chat-panel" aria-labelledby="support-chat-title"
          onKeyDown={event => {
            if (event.key === 'Escape') close()
          }}>
          <header className="support-chat-heading">
            <span className="support-chat-mark" aria-hidden="true">•••</span>
            <div>
              <h2 id="support-chat-title" tabIndex={-1} ref={title}>{isAdmin ? 'Hộp thư quản trị' : 'Hỗ trợ Tronhanh123'}</h2>
              <p>{isAdmin ? 'Đọc và trả lời tin nhắn hỗ trợ.' : 'Giải đáp về tìm phòng và đăng tin.'}</p>
            </div>
            <button type="button" onClick={close} aria-label="Thu gọn cửa sổ chat">×</button>
          </header>
          {isAdmin ? <SupportInbox onRead={unread.reload} /> : (
            <>
              {error && <p className="support-chat-error" role="alert">{error}</p>}
              {!data && !error && <p className="support-chat-status" role="status">Đang mở cửa sổ chat…</p>}
              {data?.can_recover && <RecoverChat onRecovered={reload} />}
              {data && (data.active ? (
                <div className="support-chat-thread">
                  <ChatMessages messages={data.messages} self="visitor" readPath="/read" onRead={unread.reload} />
                  <ChatComposer path="/messages" onSent={reload} label="Nhập tin nhắn" />
                </div>
              ) : <ChatContactForm contact={data.contact} onStarted={reload} onClose={close} />)}
            </>
          )}
        </section>
      )}
      <button ref={launcher} className="support-chat-launcher" type="button" aria-expanded={open}
        aria-label={unreadCount > 0 ? `${launcherLabel}, ${unreadCount} tin nhắn chưa đọc` : launcherLabel}
        aria-controls={open ? 'support-chat-panel' : undefined} onClick={open ? close : onOpen}>
        <span className="support-chat-mark" aria-hidden="true">•••</span>{launcherLabel}
        {unreadCount > 0 && <span className="support-chat-count" aria-hidden="true">{unreadCount}</span>}
      </button>
    </aside>
  )
}

export function SupportInbox({ onRead }) {
  const [selectedId, setSelectedId] = useState(null)
  const inbox = useChatFeed('/admin/conversations')
  const conversations = inbox.data?.conversations
  const contact = conversations?.find(item => item.id === selectedId)
  const conversationPath = contact ? `/admin/conversations/${contact.id}` : null
  const path = conversationPath ? `${conversationPath}/messages` : null
  const thread = useChatFeed(path)
  const reloadInbox = inbox.reload
  const refreshUnread = useCallback(() => {
    reloadInbox()
    onRead?.()
  }, [reloadInbox, onRead])

  return (
    <section className="support-inbox" aria-label="Hộp thư hỗ trợ">
      {inbox.error && <p role="alert" className="support-chat-error">{inbox.error}</p>}
      {!inbox.data && !inbox.error && <p role="status">Đang tải hộp thư…</p>}
      {conversations?.length === 0 && <p>Chưa có tin nhắn hỗ trợ.</p>}
      {conversations?.length > 0 && (
        <div className="support-inbox-grid">
          <ul aria-label="Các cuộc trò chuyện">
            {conversations.map(item => (
              <li key={item.id}>
                <button type="button" aria-pressed={selectedId === item.id} onClick={() => setSelectedId(item.id)}>
                  <strong>{item.name}</strong><span>{item.phone}</span>
                  {item.linked === false && <span>Chat cũ chưa liên kết</span>}
                  {item.unread > 0 && <span className="support-chat-count" aria-label={`${item.unread} tin nhắn chưa đọc`}>{item.unread}</span>}
                </button>
              </li>
            ))}
          </ul>
          {contact ? (
            <div className="support-inbox-thread">
              <h3>{contact.name}</h3>
              <p>{contact.phone}{contact.email && ` · ${contact.email}`}</p>
              {thread.error && <p role="alert" className="support-chat-error">{thread.error}</p>}
              {thread.data ? (
                <>
                  <ChatMessages key={contact.id} messages={thread.data.messages} self="support"
                    readPath={`${conversationPath}/read`} onRead={refreshUnread} />
                  {contact.linked === false ? (
                    <p className="support-chat-legacy">Khách cần đăng nhập và khôi phục chat cũ trước khi nhận phản hồi.</p>
                  ) : <ChatComposer key={path} path={path} onSent={thread.reload} label="Nhập lời trả lời" />}
                </>
              ) : !thread.error && <p role="status">Đang tải tin nhắn…</p>}
            </div>
          ) : <p>Chọn cuộc trò chuyện để xem và trả lời.</p>}
        </div>
      )}
    </section>
  )
}
