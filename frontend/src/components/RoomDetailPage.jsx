import { useEffect, useRef, useState } from 'react'
import './RoomDetailPage.css'

const VI_NUMBER = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 })
const VI_DATE = new Intl.DateTimeFormat('vi-VN', { dateStyle: 'medium' })
async function readRoom(url, signal) {
  const response = await fetch(url, { credentials: 'include', cache: 'no-store', signal })
  const result = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(typeof result.detail === 'string' ? result.detail : 'Không tải được thông tin. Vui lòng thử lại.')
  }
  return result
}

function RoomGallery({ images, video }) {
  const [index, setIndex] = useState(0)
  const [failed, setFailed] = useState([])
  const touchStart = useRef(null)
  const media = images.map((url, number) => ({ url, label: `Ảnh ${number + 1}` }))
  if (video) media.push({ url: video, label: 'Video', video: true })

  const active = media[index]
  const canMove = media.length > 1

  function move(step) {
    if (canMove) setIndex(current => (current + step + media.length) % media.length)
  }

  function onKeyDown(event) {
    if (!canMove || event.target.tagName === 'VIDEO') return
    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      event.preventDefault()
      move(event.key === 'ArrowLeft' ? -1 : 1)
    }
  }

  return (
    <section className="room-detail-gallery" aria-label="Ảnh và video phòng" onKeyDown={onKeyDown}>
      <div className="room-detail-stage" onTouchStart={event => { touchStart.current = event.touches[0].clientX }}
        onTouchEnd={event => {
          if (touchStart.current !== null) {
            const distance = touchStart.current - event.changedTouches[0].clientX
            if (Math.abs(distance) > 45 && !active?.video) move(distance > 0 ? 1 : -1)
          }
          touchStart.current = null
        }}>
        {!active ? (
          <>
            <img className="room-detail-illustration" src="/quang-cao-tim-phong.webp" alt="" />
            <p className="room-detail-photo-status">Ảnh minh họa</p>
          </>
        ) : failed.includes(index) ? (
          <p>Không tải được {active.video ? 'video' : 'ảnh phòng'}.</p>
        ) : active.video ? (
          <video key={active.url} src={active.url} controls playsInline preload="metadata"
            onError={() => setFailed(items => [...items, index])} />
        ) : (
          <img key={active.url} src={active.url} alt={`${active.label} của phòng`} draggable={false}
            onError={() => setFailed(items => [...items, index])} />
        )}

        {canMove && (
          <>
            <button type="button" className="room-detail-prev" aria-label="Ảnh hoặc video trước" onClick={() => move(-1)}>‹</button>
            <button type="button" className="room-detail-next" aria-label="Ảnh hoặc video tiếp theo" onClick={() => move(1)}>›</button>
          </>
        )}
        {active && <p className="room-detail-photo-status" aria-live="polite">{index + 1} / {media.length}</p>}
      </div>

      {canMove && (
        <div className="room-detail-thumbnails" aria-label="Chọn ảnh hoặc video">
          {media.map((item, number) => (
            <button key={`${item.url}-${number}`} type="button" aria-label={`Chọn ${item.label.toLowerCase()}`}
              aria-pressed={number === index} onClick={() => setIndex(number)}>
              {item.video ? <span aria-hidden="true">▶ Video</span> : <img src={item.url} alt="" loading="lazy" />}
            </button>
          ))}
        </div>
      )}
    </section>
  )
}

function RoomContact({ room, url, onSave, saved, saving }) {
  const [phone, setPhone] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const poster = room.poster?.name || 'Người đăng tin'
  const initials = poster.trim().split(/\s+/).slice(-2).map(word => word[0]).join('').toLocaleUpperCase('vi-VN')

  async function reveal() {
    setLoading(true)
    setError('')
    try {
      const result = await readRoom(`${url}/contact`)
      setPhone(result.phone)
    } catch (failure) {
      setError(failure.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <aside className="room-detail-contact" aria-labelledby="room-contact-title">
      <header><h2 id="room-contact-title">{room.is_reference ? 'Thông tin liên hệ' : 'Liên hệ người đăng'}</h2></header>
      <div className="room-detail-contact-body">
        {room.is_reference ? <p>Tin thuộc bộ dữ liệu tham khảo. Chưa có số điện thoại của người cho thuê.</p> : (
          <>
            <div className="room-detail-poster"><span aria-hidden="true">{initials}</span><strong>{poster}</strong></div>
            {room.poster?.has_phone ? (
              phone ? <a className="room-detail-primary" href={`tel:${phone}`} aria-label={`Gọi ${phone}`}><span aria-hidden="true">☎</span> {phone}</a> : (
                <button type="button" className="room-detail-primary" onClick={reveal} disabled={loading}>
                  <span aria-hidden="true">☎</span>{loading ? 'Đang lấy số…' : 'Hiện số điện thoại'}
                </button>
              )
            ) : <p>Chưa có số điện thoại liên hệ cho tin này.</p>}
          </>
        )}
        {error && <p role="alert" className="room-detail-error">{error}</p>}
        {room.status === 'da_duyet' && !room.is_reference && (
          <button type="button" className="room-detail-save" aria-pressed={saved} disabled={saving} onClick={onSave}>
            <span aria-hidden="true">{saved ? '♥' : '♡'}</span> {saved ? 'Đã lưu phòng' : 'Lưu phòng'}
          </button>
        )}
      </div>
    </aside>
  )
}

export default function RoomDetailPage({ api, roomId, mediaUrl, getImages, formatPrice, onSave, saved, saving, renderAnalysis }) {
  const [result, setResult] = useState(null)
  const [version, setVersion] = useState(0)
  const referenceListing = /^(hn|hcm|dn)-\d{5}$/.test(roomId)
  const url = referenceListing
    ? `${api}/api/rental-study/listings/${roomId}`
    : `${api}/api/rooms/${roomId}`

  useEffect(() => {
    const controller = new AbortController()
    readRoom(url, controller.signal)
      .then(data => { if (!controller.signal.aborted) setResult({ room: data.data }) })
      .catch(error => { if (!controller.signal.aborted) setResult({ error: error.message }) })
    return () => controller.abort()
  }, [url, version])

  const room = result?.room
  useEffect(() => {
    if (!room) return
    const previousTitle = document.title
    document.title = `${room.title} | Tronhanh123`
    return () => { document.title = previousTitle }
  }, [room])

  if (!room) {
    return (
      <main className="room-detail-state directory-panel">
        <a href="/#danh-sach">← Danh sách phòng</a>
        {result?.error ? (
          <>
            <h1>Chi tiết phòng</h1>
            <p role="alert">{result.error}</p>
            <button type="button" className="room-detail-save" onClick={() => { setResult(null); setVersion(value => value + 1) }}>Tải lại</button>
          </>
        ) : <p role="status">Đang tải chi tiết phòng…</p>}
      </main>
    )
  }

  return (
    <main className="room-detail-page" aria-labelledby="room-detail-title">
      <nav className="room-detail-breadcrumb" aria-label="Đường dẫn tin đăng">
        <a href="/">Trang chủ</a><span aria-hidden="true">/</span>
        <a href={`/?city=${room.city || 'hn'}#danh-sach`}>Phòng trọ {room.city_label || 'Hà Nội'}</a>
        {room.district && <><span aria-hidden="true">/</span><span>{room.district}</span></>}
      </nav>

      <RoomGallery images={getImages(room).map(mediaUrl)} video={mediaUrl(room.video)} />

      <section className="room-detail-summary directory-panel">
        {room.is_reference && <p className="room-detail-label">Tin tham khảo</p>}
        {room.status !== 'da_duyet' && <p className="room-detail-label">{room.status === 'cho_duyet' ? 'Đang chờ duyệt' : 'Chưa được duyệt'}</p>}
        <h1 id="room-detail-title">{room.title}</h1>
        <p className="room-detail-address">{room.address}</p>
        <dl className="room-detail-facts">
          <div><dt>{room.is_reference ? 'Giá thuê ước tính' : 'Giá thuê'}</dt><dd>{formatPrice(room.price)}</dd></div>
          <div><dt>Diện tích</dt><dd>{VI_NUMBER.format(room.area)} m²</dd></div>
          {room.created_at && <div><dt>Ngày đăng</dt><dd>{VI_DATE.format(new Date(room.created_at))}</dd></div>}
        </dl>
      </section>

      <RoomContact key={room.id} room={room} url={url} onSave={onSave} saved={saved} saving={saving} />

      <section className="room-detail-description directory-panel">
        <h2>Mô tả phòng</h2>
        <p>{room.description || 'Chưa có mô tả chi tiết.'}</p>
      </section>

      <div className="room-detail-analysis">{renderAnalysis(room)}</div>
    </main>
  )
}
