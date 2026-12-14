import support from './support-faq.json'

function normalize(text) {
  const plain = text.toLowerCase().normalize('NFKD').replace(/\p{Diacritic}/gu, '').replace(/đ/g, 'd')
  return plain.replace(/[^a-z0-9]+/g, ' ').trim()
}

function trigrams(normalized) {
  const padded = ` ${normalized} `
  const grams = new Set()
  for (let index = 0; index <= padded.length - 3; index += 1) {
    grams.add(padded.slice(index, index + 3))
  }
  return grams
}

const exact = new Map(support.guides.flatMap(entry => entry.questions.map(question => [normalize(question), entry])))
const examples = Array.from(exact, ([question, entry]) => ({ entry, grams: trigrams(question) }))
const topic = new RegExp(support.topicPattern)

export function getOfflineReply(question) {
  const normalized = normalize(question)
  let match = exact.get(normalized)
  if (!match && !topic.test(normalized)) return support.outOfScope

  if (!match) {
    const query = trigrams(normalized)
    let bestScore = 0.38
    for (const { entry, grams } of examples) {
      let overlap = 0
      for (const gram of query) {
        if (grams.has(gram)) overlap += 1
      }
      const score = overlap ? overlap / Math.sqrt(query.size * grams.size) : 0
      if (score > bestScore) {
        bestScore = score
        match = entry
      }
    }
  }

  if (match?.id === 'human') return 'Khi có kết nối, hãy mở Chat với admin để gửi yêu cầu cho quản trị viên.'
  if (match?.id === 'search_help') return 'Khi có kết nối, bạn có thể lọc theo quận/huyện, giá và diện tích ở trang chủ, hoặc nhờ trợ lý gợi ý phòng.'
  return match?.answer ?? 'Mình có thể hướng dẫn đăng tin, xem tin chờ duyệt, lưu phòng hoặc xem số liên hệ. Bạn có thể hỏi về phòng đang cho thuê sau khi kết nối lại.'
}
