const lines = document.querySelector('#lines')
const samples = [
  'Guten Morgen und herzlich willkommen!',
  'Schön, dass ihr heute hier seid.',
  'Wir feiern gemeinsam Gottesdienst.',
  'Lasst uns einen Moment zur Ruhe kommen.',
  'Was hat euch diese Woche besonders bewegt?',
  'Vielleicht war es eine Begegnung, die euch Mut gemacht hat.',
  'Manchmal genügt ein einziges Wort.',
  'Davon handelt auch unser nächstes Lied.'
]
let index = 2
let timer
let demo = true

function layout() {
  const rows = [...lines.children].reverse()
  if (!rows.length) return
  const current = rows[0]
  current.style.fontSize = ''
  // Keep long utterances clear of the header and controls.
  const limit = innerHeight * 0.6
  while (current.offsetHeight > limit) {
    const size = parseFloat(getComputedStyle(current).fontSize)
    if (size <= 10) break
    current.style.fontSize = Math.max(10, size * .9) + 'px'
  }
  let y = current.offsetHeight / 2
  rows.forEach((row, i) => {
    y -= row.offsetHeight
    row.style.transform = 'translateY(' + y + 'px)'
    row.style.opacity = [1, .48, .21, .08, 0][i]
    y -= innerHeight * .05
  })
}

function appendSentence(text) {
  const row = document.createElement('p')
  row.textContent = text
  row.style.opacity = 0
  row.style.transform = 'translateY(6vh)'
  lines.append(row)
  if (lines.childElementCount > 5) lines.firstChild.remove()
  layout()
}

function showContext() {
  lines.replaceChildren()
  samples.slice(Math.max(0, index - 3), index + 1).forEach(appendSentence)
}

function step(direction) {
  if (!demo) return
  index = (index + direction + samples.length) % samples.length
  if (direction > 0) appendSentence(samples[index])
  else showContext()
}

const play = document.querySelector('#play')
function playback(enabled) {
  clearInterval(timer)
  timer = enabled ? setInterval(() => step(1), 6000) : null
  play.title = enabled ? 'Pause (Leertaste)' : 'Abspielen (Leertaste)'
  play.setAttribute('aria-label', play.title)
  play.querySelector('path').setAttribute('d', enabled ?
    'M6 5h3v14H6zM15 5h3v14h-3z' : 'M7 4l12 8-12 8z')
}

window.setSubtitle = function(text, newSentence = true) {
  if (typeof text !== 'string' || !text.trim()) return
  if (demo) {
    playback(false)
    demo = false
    document.querySelector('.controls').style.display = 'none'
    document.querySelector('.status').textContent = 'Live'
    lines.replaceChildren()
  }
  if (newSentence || !lines.lastChild) appendSentence(text)
  else {
    lines.lastChild.textContent = text
    layout()
  }
}

function fullscreen() {
  if (document.fullscreenElement) document.exitFullscreen()
  else document.documentElement.requestFullscreen()
}
document.querySelector('#full').onclick = fullscreen
play.onclick = () => playback(!timer)
document.querySelector('#prev').onclick = () => step(-1)
document.querySelector('#next').onclick = () => step(1)
addEventListener('keydown', e => {
  if (document.querySelector('#picker').open || e.target.matches('input,select')) return
  if (e.altKey || e.ctrlKey || e.metaKey) return
  if (e.key.toLowerCase() === 'f') fullscreen()
  if (e.key === 'ArrowRight') step(1)
  if (e.key === 'ArrowLeft') step(-1)
  if (demo && e.code === 'Space') {
    e.preventDefault()
    if (!e.repeat) playback(!timer)
  }
})
addEventListener('resize', layout)
if (location.protocol === 'file:') {
  showContext()
  playback(true)
} else {
  demo = false
  document.querySelector('.controls').style.display = 'none'
  const status = document.querySelector('.status')
  lines.lang = 'en'
  const picker = document.querySelector('#picker')
  const devices = document.querySelector('#devices')
  const hint = document.querySelector('#hint')
  const inputButton = document.querySelector('#inputButton')
  const start = document.querySelector('#start')
  const stop = document.querySelector('#stop')
  const refresh = document.querySelector('#refresh')
  const model = document.querySelector('#model')
  const mode = document.querySelector('#mode')
  const qualityOption = mode.querySelector('[value="quality"]')
  let previousMode = 'balanced'
  let installed = false
  mode.onchange = async () => {
    if (mode.value === 'quality' && !installed) {
      if (!confirm('Quality benötigt Qwen 2.5 und die CPU-Laufzeit von llama.cpp. Jetzt von Hugging Face und GitHub herunterladen (ca. 1,2 GB)?')) {
        mode.value = previousMode
        return
      }
      busy = true
      const controls = [...picker.querySelectorAll('button,select')].filter(el => !el.disabled)
      controls.forEach(el => el.disabled = true)
      hint.textContent = 'Quality wird heruntergeladen …'
      try {
        const response = await fetch('/download', {
          method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify('quality')
        })
        if (!response.ok) throw Error()
        installed = true
        qualityOption.textContent = 'Quality · Glossar und lokale KI'
      } catch {
        mode.value = previousMode
        hint.textContent = 'Download fehlgeschlagen. Prüfe Internetverbindung und Speicherplatz.'
        return
      } finally {
        controls.forEach(el => el.disabled = false)
        busy = false
      }
    }
    previousMode = mode.value
    hint.textContent = 'Mit „Starten“ oder „Übernehmen“ wird die Korrektur aktiviert.'
  }
  let selected
  let models = []
  model.onchange = async () => {
    const choice = models.find(m => m.id === model.value)
    if (choice.installed) {
      selected = choice.id
      hint.textContent = 'Modell mit „Starten“ oder „Übernehmen“ aktivieren.'
      return
    }
    if (!confirm(choice.label + ' von Hugging Face herunterladen? (ca. ' + choice.size + ')')) {
      model.value = selected
      return
    }
    busy = true
    const controls = [...picker.querySelectorAll('button,select')].filter(el => !el.disabled)
    controls.forEach(el => el.disabled = true)
    hint.textContent = choice.label + ' wird heruntergeladen … Fortschritt im Terminal.'
    try {
      const result = await fetch('/download', {
        method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(choice.id)
      })
      if (!result.ok) throw Error()
      choice.installed = true
      selected = choice.id
      model.selectedOptions[0].textContent = choice.label
      hint.textContent = 'Download fertig. Mit „Starten“ oder „Übernehmen“ aktivieren.'
    } catch {
      model.value = selected
      hint.textContent = 'Download fehlgeschlagen. Prüfe Internetverbindung und Speicherplatz.'
    } finally {
      controls.forEach(el => el.disabled = false)
      start.disabled = !devices.value || !selected
      busy = false
    }
  }
  let busy = false
  let previousError = ''
  inputButton.hidden = false

  async function configure(action) {
    if (busy) return
    busy = true
    if (!picker.open) picker.showModal()
    picker.querySelectorAll('button,select').forEach(el => el.disabled = true)
    hint.textContent = typeof action === 'number' ? 'Sprachmodelle werden geladen …' : 'Geräte werden gesucht …'
    try {
      if (action !== undefined) {
        const response = await fetch('/input', {
          method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(typeof action === 'number' ? {device: action, model: selected, mode: mode.value} : action)
        })
        if (!response.ok) throw Error()
      }
      const state = await (await fetch('/devices')).json()
      mode.value = previousMode = state.mode
      installed = state.quality
      qualityOption.textContent = 'Quality · Glossar und lokale KI' + (installed ? '' : ' · Download 1,2 GB')
      models = state.models
      selected = models.find(m => m.id === state.model && m.installed)?.id || ''
      model.replaceChildren()
      if (!selected) model.add(new Option('Modell auswählen …', ''))
      for (const m of models) {
        const label = m.label + (m.installed ? '' : ' · Download ' + m.size)
        model.add(new Option(label, m.id, false, m.id === selected))
      }
      devices.replaceChildren()
      for (const {id, label} of state.devices) {
        devices.add(new Option(label, id, false, id === (state.active ?? state.preferred)))
      }
      const active = state.active !== null
      if (!devices.length) devices.add(new Option('Kein Eingang gefunden', ''))
      stop.hidden = !active
      refresh.hidden = active
      start.textContent = active ? 'Übernehmen' : 'Starten'
      hint.textContent = state.error || (!state.devices.length
        ? 'Schließe ein Mikrofon an und aktualisiere die Liste.'
        : active ? 'Zum Suchen neuer Geräte zuerst die Aufnahme stoppen.'
        : 'Die Übersetzung läuft lokal. Die Aufnahme beginnt mit „Starten“.')
      if (active && typeof action === 'number') picker.close()
    } catch {
      hint.textContent = 'Verbindung fehlgeschlagen. Prüfe, ob Start.cmd läuft.'
    } finally {
      busy = false
      picker.querySelectorAll('button,select').forEach(el => el.disabled = false)
      devices.disabled = !devices.value
      start.disabled = !devices.value || !selected
    }
  }
  inputButton.onclick = () => configure()
  document.querySelector('#close').onclick = () => picker.close()
  picker.oncancel = e => { if (busy) e.preventDefault() }
  start.onclick = () => configure(Number(devices.value))
  stop.onclick = () => configure('stop')
  refresh.onclick = () => configure('refresh')
  fetch('/devices').then(r => r.json()).then(s => {
    if (s.active === null) configure()
  }).catch(() => configure())
  const spectrum = document.querySelector('#spectrum')
  const toggle = document.querySelector('#toggle')
  const level = document.querySelector('#level')
  let visible = true
  let listening = false
  let heard = -Infinity
  toggle.hidden = false
  toggle.onclick = () => {
    visible = !visible
    toggle.setAttribute('aria-pressed', String(visible))
    spectrum.hidden = !visible || !listening
  }
  addEventListener('keydown', e => {
    if (!e.target.matches('input,select') && !picker.open && !e.repeat && !e.ctrlKey && !e.altKey && !e.metaKey && e.key.toLowerCase() === 's') toggle.click()
  })
  function draw(bars) {
    spectrum.hidden = !visible || !listening
    if (spectrum.hidden) return
    if (bars.length && spectrum.childElementCount !== bars.length) {
      spectrum.replaceChildren(...bars.map(() => document.createElement('i')))
    }
    Array.from(spectrum.children).forEach((bar, i) => {
      bar.style.height = (bars[i] || 0) + '%'
    })
  }
  let last = 0, lastVerse = 0
  async function poll() {
    try {
      const response = await fetch(visible && listening ? '/caption?meter' : '/caption', { signal: AbortSignal.timeout(3000) })
      const [id, , english, active, error, db, bars, partial, revision] = await response.json()
      listening = active !== null
      if (!listening) heard = -Infinity
      else if (db > -65) heard = performance.now()
      const quiet = performance.now() - heard > 1500
      status.textContent = !listening ? 'Inaktiv' : partial ? 'Sprache erkannt' :
        quiet ? 'Kein Signal / sehr leise' : english ? 'Live · DE → EN' : 'Signal · Warte auf Sprache'
      level.textContent = listening ? 'Eingangspegel · ' + (db <= -100 ? 'Stille' : db + ' dBFS') : ''
      draw(bars)
      if (!english || active === null) lines.replaceChildren()
      if (error && error !== previousError && !busy) configure()
      previousError = error
      if (active !== null && id !== last && english) window.setSubtitle(english)
      if (revision !== lastVerse) window.refreshVerse()
      lastVerse = revision
      last = id
    } catch {
      listening = false
      draw([])
      level.textContent = ''
      status.textContent = 'Verbindung unterbrochen'
      lines.replaceChildren()
      last = 0
    }
    setTimeout(poll, visible && listening ? 100 : 300)
  }
  poll()
}


