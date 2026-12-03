// Helpdesk: the little JavaScript htmx does not cover (keyboard shortcuts, theme,
// counters, drag and drop, dialogs). Everything else is server-rendered HTML.

// Theme: follows the system until the user picks one; the choice is remembered.
function toggleTheme() {
  const root = document.documentElement
  const dark = root.dataset.theme ? root.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches
  root.dataset.theme = dark ? 'light' : 'dark'
  try { localStorage.setItem('theme', root.dataset.theme) } catch (e) {}
}

// Narrow screens: the sidebar slides in behind the Menu button.
function toggleNav(button) {
  const open = document.body.classList.toggle('nav-open')
  _$$('.menu-button').forEach(b => b.setAttribute('aria-expanded', open))
}

// Rows already loaded in the list (live refreshes re-render that many).
function loadedRows() { return _$$('#rows tr[data-id]').length }

document.addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault()
    _$('#search')?.focus()
    _$('#search')?.select()
  } else if (e.key === 'Escape') {
    if (_$('dialog[open]')) return  // the native dialog handles its own Escape
    const menu = _$('details.dropdown[open]')
    if (menu) { menu.open = false; menu.querySelector('summary').focus(); return }
    if (document.body.classList.contains('nav-open')) return toggleNav()
    _$('#close-panel')?.click()
  }
})

// Dropdowns (Pico <details class="dropdown">) close when clicking elsewhere.
document.addEventListener('click', e => {
  _$$('details.dropdown[open]').forEach(d => { if (!d.contains(e.target)) d.open = false })
})

// Live counters under text fields: "{trimmed length}/{max}".
function updateCounter(input) {
  const counter = document.getElementById(input.dataset.counter)
  if (counter) counter.textContent = `${input.value.trim().length}/${input.dataset.max}`
}
document.addEventListener('input', e => { if (e.target.dataset?.counter) updateCounter(e.target) })
document.addEventListener('reset', e => setTimeout(() => _$$('[data-counter]', e.target).forEach(updateCounter)))

// Live refreshes never overwrite a field the user is editing or has left invalid.
document.addEventListener('htmx:oobBeforeSwap', e => {
  const t = e.detail.target
  if (t.matches?.('[data-live-field]') && (t.contains(document.activeElement) || t.querySelector('.error:not(:empty)')))
    e.detail.shouldSwap = false
})

// Mark the list row of the ticket open in the panel.
htmx.onLoad(() => {
  const open = _$('#panel')?.dataset.ticket
  _$$('#rows tr.current').forEach(r => { if (r.dataset.id !== open) r.classList.remove('current') })
  if (open) _$(`#row-${open}`)?.classList.add('current')
})

// The export is ready: start the download.
document.addEventListener('download', e => { window.location.href = e.detail.url })

// New content from htmx: open modal dialogs, make board columns sortable.
proc_htmx('dialog[data-modal]', d => { if (!d.open) d.showModal() })
proc_htmx('.board .cards', el => {
  if (!window.Sortable) return
  Sortable.create(el, {
    group: 'board', animation: 150, filter: 'select, a', preventOnFilter: false,
    ghostClass: 'card-ghost', chosenClass: 'sortable-chosen',
    onAdd: e => htmx.ajax('POST', '/board/move', {
      source: '#board', target: '#board', values: { id: e.item.dataset.id, status: e.to.dataset.status } }),
  })
})

// Drop zone: show the chosen files, flag the ones over 5 MB straight away.
document.addEventListener('change', e => {
  if (e.target.id !== 'n-files') return
  const list = _$('#n-file-list'), error = _$('#n-files-error')
  const big = [...e.target.files].filter(f => f.size > 5 * 1024 * 1024)
  list.replaceChildren(...[...e.target.files].map(f => $E('li', { class: f.size > 5242880 ? 'too-big' : '' },
    [`${f.name} · ${f.size < 1048576 ? Math.ceil(f.size / 1024) + ' KB' : (f.size / 1048576).toFixed(1) + ' MB'}`])))
  error.textContent = big.length ? `${big.map(f => f.name).join(', ')}: File is too large (max 5 MB)` : ''
})
for (const type of ['dragenter', 'dragover', 'dragleave', 'drop']) {
  document.addEventListener(type, e => {
    const zone = e.target.closest?.('.dropzone')
    if (zone) zone.classList.toggle('dragging', type === 'dragenter' || type === 'dragover')
  })
}
