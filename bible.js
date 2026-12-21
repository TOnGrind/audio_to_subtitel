if (location.protocol !== 'file:') {
  const byId = id => document.getElementById(id)
  const view = byId('view'), passage = byId('passage'), form = byId('lookup')
  const verse = byId('verseText'), title = byId('citation'), input = byId('address')
  const back = byId('backVerse'), next = byId('nextVerse')
  const languages = byId('languages'), note = byId('verseNote')
  let current = null, offset = 0, count = 1
  const trail = []
  byId('demoLabel').hidden = true
  view.hidden = false
  function render() {
    if (passage.hidden) return
    const dual = languages.value === 'both'
    const english = languages.value === 'en'
    verse.classList.toggle('dual', dual && !!current?.rows)
    verse.style.fontSize = ''
    note.textContent = ''
    verse.replaceChildren()
    if (!current?.rows) {
      title.textContent = current?.ref || 'Bibelstelle'
      verse.textContent = current?.error || 'Nenne eine Bibelstelle oder gib sie unten ein.'
      back.disabled = next.disabled = true
      return
    }
    const first = current.start + offset
    const base = parseFloat(getComputedStyle(verse).fontSize)
    const minimum = Math.min(base, Math.max(17, innerHeight * .031))
    function fill(n) {
      const range = first + (n > 1 ? '–' + (first+n-1) : '')
      const de = current.deChapter + ',' + range
      const en = current.chapter + ':' + range
      title.textContent = dual ? de + '  ·  ' + en : english ? en + '  ·  ASV' : de + '  ·  Schlachter 2000'
      const hints = []
      if (current.source === "quote") hints.push("Zitat erkannt")
      if (current.rows.length > n) hints.push('Verse ' + current.start + '–' + (current.start+current.rows.length-1) + '  ·  ← →')
      if (dual && current.different) hints.push('Verszählung der Ausgaben weicht ab')
      note.textContent = hints.join('   ·   ')
      verse.replaceChildren()
      if (dual) {
        for (const name of ['Schlachter 2000', 'American Standard Version']) {
          const label = document.createElement('small')
          label.textContent = name
          verse.append(label)
        }
      }
      for (let i=offset; i<offset+n; i++) {
        for (const lang of dual ? ['de','en'] : [languages.value]) {
          const cell = document.createElement('div')
          cell.lang = lang
          const num = document.createElement('b')
          num.textContent = current.start + i
          const body = lang === 'de' ? current.german[i] : current.rows[i]
          cell.append(num, body || (lang === 'de' ? 'Vers nicht verfügbar' : 'Verse unavailable'))
          verse.append(cell)
        }
      }
    }
    // Prefer multiple complete verses; paginate before text gets too small.
    count = Math.min(5,current.rows.length-offset)
    for (; count>0; count--) {
      fill(count)
      verse.style.fontSize = minimum + 'px'
      if (passage.scrollHeight <= passage.clientHeight || count === 1) break
    }
    for (let size=base; size>=12; size--) {
      verse.style.fontSize = size+'px'
      if (passage.scrollHeight <= passage.clientHeight) break
    }
    back.disabled = first <= 1
    next.disabled = first + count > current.limit
  }
  languages.onchange = () => {
    trail.length = 0
    render()
    languages.blur()
  }
  window.refreshVerse = async () => {
    if (passage.hidden) return
    try {
      const result = await (await fetch('/verse')).json()
      if (result?.ref === current?.ref && result?.error === current?.error && result?.source === current?.source) return
      trail.length = 0
      current = result
      offset = 0
    } catch {
      current = {error:'Bibeldienst nicht erreichbar'}
    }
    render()
  }
  view.onchange = () => {
    const reading = view.value === 'verse'
    document.querySelector('main').hidden = reading
    languages.hidden = passage.hidden = form.hidden = !reading
    view.blur()
    if (reading) {
      render()
      window.refreshVerse()
    } else layout()
  }
  async function lookup(text) {
    try {
      const response = await fetch('/verse', {method:'POST', headers:{'Content-Type':'application/json'},body:JSON.stringify(text)})
      if (!response.ok) throw Error()
      await window.refreshVerse()
    } catch {
      current = {error:'Bibelstelle nicht gefunden. Bitte Eingabe prüfen.'}
      render()
    }
  }
  form.onsubmit = e => {
    e.preventDefault()
    lookup(input.value.trim() || input.placeholder)
    input.blur()
  }
  function move(delta) {
    if (!current?.rows || (delta < 0 ? back : next).disabled) return
    const pos = delta > 0 ? offset + count : (trail.pop() ?? offset - 1)
    if (pos >= 0 && pos < current.rows.length) {
      if (delta > 0) trail.push(offset)
      offset = pos
      render()
    } else lookup(current.chapter + ':' + (current.start + pos))
  }
  back.onclick = () => move(-1)
  next.onclick = () => move(1)
  addEventListener('keydown', e => {
    if (passage.hidden || byId('picker').open || e.target.matches('input,select') || e.altKey || e.ctrlKey) return
    if (e.key === 'ArrowLeft') move(-1)
    if (e.key === 'ArrowRight') move(1)
  })
  addEventListener('resize', render)
}
