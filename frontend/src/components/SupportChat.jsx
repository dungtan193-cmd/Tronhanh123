import { useCallback, useEffect, useRef, useState } from 'react'
import { getOfflineReply } from './offlineSupport'
import usePollingResource from './usePollingResource'
import './SupportChat.css'

const CHAT_API = 'http://localhost:8000/api/support-chat'
const TIME = new Intl.DateTimeFormat('vi-VN', { hour: '2-digit', minute: '2-digit' })

async function requestChat(path, { body, signal } = {}) {
  let response
  try {
    response = await fetch(`${CHAT_API}${path}`, {
      method: body ? 'POST' : 'GET',
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
      credentials: 'include',
      cache: 'no-store',
      signal,
    })
  } catch (error) {
    if (signal?.aborted) throw error
    throw Object.assign(new Error('Không kết nối được với máy chủ chat.'), { unavailable: true })
  }
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    const detail = typeof data.detail === 'string' ? data.detail : data.detail?.[0]?.msg
    throw Object.assign(new Error(detail?.replace('Value error, ', '') || 'Chat đang tạm gián đoạn. Vui lòng thử lại.'),
      { unavailable: response.status >= 500 })
  }
  return data
}

function useChatFeed(path) {
  return usePollingResource(path, requestChat)
}

function ChatMessages({ messages, self, readPath, onRead, emptyText = 'Chưa có tin nhắn.' }) {
  const log = useRef(null)
  const lastId = messages.at(-1)?.id
  const lastServerId = messages.findLast(message => !message.offline)?.id

  useEffect(() => {
    const list = log.current
    list.scrollTop = list.scrollHeight
  }, [lastId])

  useEffect(() => {
    if (!lastServerId || !readPath) return
    const controller = new AbortController()
    let marked = false

    async function markRead() {
      if (marked || document.hidden) return
      try {
        await requestChat(readPath, { body: { message_id: lastServerId }, signal: controller.signal })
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
  }, [lastServerId, readPath, onRead])

  return (
    <ol className="support-chat-messages" ref={log} role="log" aria-label="Tin nhắn" aria-live="polite">
      {messages.length === 0 && <li className="support-chat-empty">{emptyText}</li>}
      {messages.map(message => (
        <li key={message.id} className={message.sender === self ? 'support-chat-own' : message.sender === 'bot' ? 'support-chat-bot' : undefined}>
          <span className="support-chat-author">
            {({ support: 'Quản trị viên', bot: 'Trợ lý AI', visitor: self === 'visitor' ? 'Bạn' : 'Khách' })[message.sender]}
            {message.offline && ' · Ngoại tuyến'}
          </span>
          <p>{message.body}</p>
          {message.links?.filter(link => /^\/phong\/\d+$/.test(link.href)).map(link => (
            <a className="support-chat-room" key={link.href} href={link.href}>{link.label}</a>
          ))}
          <time dateTime={message.created_at}>{TIME.format(new Date(message.created_at))}</time>
        </li>
      ))}
    </ol>
  )
}

function ChatComposer({ path, onSent, label, offline, onOffline }) {
  const [message, setMessage] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')

  async function send(event) {
    event.preventDefault()
    const body = message.trim()
    if (!body || sending) return
    setError('')
    if (offline && onOffline) {
      onOffline(body)
      setMessage('')
      return
    }
    setSending(true)
    try {
      await requestChat(path, { body: { body } })
      setMessage('')
      onSent()
    } catch (failure) {
      if (failure.unavailable && onOffline) {
        onOffline(body)
        setMessage('')
        onSent()
      } else {
        setError(failure.message)
      }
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

function AdminContactChat({ onRead, onClose }) {
  const { data, error, unavailable, reload } = useChatFeed('/messages')
  return (
    <>
      {error && <p className="support-chat-error" role="alert">{error}</p>}
      {!data && !error && <p className="support-chat-status" role="status">Đang mở cuộc trò chuyện…</p>}
      {!error && data?.can_recover && <RecoverChat onRecovered={reload} />}
      {data?.active && (!error || unavailable) && (
        <div className="support-chat-thread">
          <ChatMessages messages={data.messages} self="visitor" readPath={unavailable ? undefined : '/read'}
            onRead={onRead} emptyText="Gửi câu hỏi để quản trị viên xem và phản hồi." />
          <ChatComposer path="/messages" onSent={reload} label="Nhắn cho quản trị viên" />
        </div>
      )}
      {!error && data && !data.active && <ChatContactForm contact={data.contact} onStarted={reload} onClose={onClose} />}
    </>
  )
}

function AssistantChat({ open, onRead }) {
  const [offlineMessages, setOfflineMessages] = useState([])
  const { data, error, unavailable, reload } = useChatFeed(open ? '/ai/messages' : null)
  if (!open) return null

  function answerOffline(body) {
    const created_at = new Date().toISOString()
    const answer = getOfflineReply(body)
    setOfflineMessages(previous => [
      ...previous,
      { id: `offline-${previous.length}`, sender: 'visitor', body, created_at, offline: true },
      { id: `offline-${previous.length + 1}`, sender: 'bot', body: answer, created_at, offline: true },
    ])
  }

  const messages = [...(data?.messages ?? []), ...offlineMessages]
    .sort((left, right) => Date.parse(left.created_at) - Date.parse(right.created_at))

  return (
    <>
      {unavailable ? (
        <p className="support-chat-offline" role="status">
          <strong>Chế độ ngoại tuyến</strong>
          Trợ lý vẫn có thể giải đáp câu hỏi cơ bản. Tin nhắn ngoại tuyến chỉ hiển thị ở cửa sổ này.
        </p>
      ) : error && <p className="support-chat-error" role="alert">{error}</p>}
      {!data && !error && <p className="support-chat-status" role="status">Đang mở Trợ lý AI…</p>}
      {(unavailable || (!error && data?.active)) && (
        <div className="support-chat-thread">
          {!unavailable && data?.uses_openai && (
            <p className="support-chat-provider">
              Trợ lý dùng OpenAI. Một số tin gần đây trong cuộc trò chuyện này được gửi đến OpenAI để tạo câu trả lời.
            </p>
          )}
          <ChatMessages messages={messages} self="visitor" readPath={unavailable ? undefined : '/ai/read'} onRead={onRead}
            emptyText={unavailable ? 'Thử hỏi “Làm sao để đăng tin?”' : 'Thử hỏi “Tìm phòng ở Cầu Giấy dưới 8 triệu” hoặc “Làm sao để đăng tin?”'} />
          <ChatComposer path="/ai/messages" onSent={reload} offline={unavailable} onOffline={answerOffline} label="Hỏi Trợ lý AI" />
        </div>
      )}
    </>
  )
}

function ChatLauncher({ buttonRef, channel, label, open, unread, onToggle }) {
  return (
    <button ref={buttonRef} className={`support-chat-launcher support-chat-launcher--${channel}`} type="button"
      aria-expanded={open} aria-label={unread > 0 ? `${label}, ${unread} tin nhắn chưa đọc` : label}
      aria-controls={open ? `support-chat-panel-${channel}` : undefined} onClick={onToggle}>
      <span className="support-chat-mark" aria-hidden="true">{channel === 'ai' ? '✦' : '•••'}</span>{label}
      {unread > 0 && <span className="support-chat-count" aria-hidden="true">{unread}</span>}
    </button>
  )
}

export default function SupportChat({ openChannel, onOpen, onClose, signedIn, isAdmin }) {
  const supportLauncher = useRef(null)
  const aiLauncher = useRef(null)
  const title = useRef(null)
  const unread = useChatFeed(signedIn ? '/unread' : null)
  const aiUnread = useChatFeed(signedIn && !isAdmin ? '/ai/unread' : null)
  const isAi = openChannel === 'ai'
  const supportLabel = isAdmin ? 'Hộp thư hỗ trợ' : 'Chat với admin'
  const channelTitle = isAi ? 'Trợ lý AI' : isAdmin ? 'Hộp thư quản trị' : 'Chat với quản trị viên'
  const channelDescription = isAi ? 'Chỉ hỗ trợ tìm, thuê và đăng tin phòng trọ.'
    : isAdmin ? 'Đọc và trả lời tin nhắn hỗ trợ.' : 'Gửi câu hỏi trực tiếp đến đội hỗ trợ.'

  useEffect(() => {
    if (openChannel) title.current?.focus()
  }, [openChannel])

  function close() {
    onClose()
    const launcher = isAi ? aiLauncher : supportLauncher
    launcher.current?.focus()
  }

  function toggle(channel) {
    if (openChannel === channel) close()
    else onOpen(channel)
  }

  return (
    <aside className={`support-chat-widget${signedIn ? ' support-chat-widget--above-analysis' : ''}${isAdmin ? ' support-chat-widget--admin' : ''}`}
      aria-label="Chat hỗ trợ Tronhanh123">
      <section hidden={!openChannel} className={`support-chat-panel${isAi ? ' support-chat-panel--ai' : ''}`}
        id={openChannel ? `support-chat-panel-${openChannel}` : undefined} aria-labelledby="support-chat-title"
        onKeyDown={event => {
          if (event.key === 'Escape') close()
        }}>
        <header className="support-chat-heading">
          <span className="support-chat-mark" aria-hidden="true">{isAi ? '✦' : '•••'}</span>
          <div>
            <h2 id="support-chat-title" tabIndex={-1} ref={title}>{channelTitle}</h2>
            <p>{channelDescription}</p>
          </div>
          <button type="button" onClick={close} aria-label="Thu gọn cửa sổ chat">×</button>
        </header>
        {openChannel === 'support' && signedIn && (
          isAdmin ? <SupportInbox onRead={unread.reload} /> : <AdminContactChat onRead={unread.reload} onClose={close} />
        )}
        {signedIn && !isAdmin && <AssistantChat open={isAi} onRead={aiUnread.reload} />}
      </section>
      <div className="support-chat-launchers">
        <ChatLauncher buttonRef={supportLauncher} channel="support" label={supportLabel} open={openChannel === 'support'}
          unread={unread.data?.unread ?? 0} onToggle={() => toggle('support')} />
        {!isAdmin && <ChatLauncher buttonRef={aiLauncher} channel="ai" label="Trợ lý AI" open={isAi}
          unread={aiUnread.data?.unread ?? 0} onToggle={() => toggle('ai')} />}
      </div>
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
