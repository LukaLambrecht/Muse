// Muse web interface
//
// Notes:
// - The browser window keeps no state of its own; the full state
//   is contained in the python server. The server pushes the full player
//   state on every change and also once per second, and the page re-renders
//   from that. This allows for multiple browser windows on different devices
//   to interact with the server without conflicts.
// - Interaction in the other direction (browser to server, e.g. via buttons)
//   are sent via POST requests.

const $ = (id) => document.getElementById(id);

let latest = null;        // last state received from the server; used for rendering.
let tracklist = [];       // track list; only sent when it changes, so kept separately.
let receivedAt = 0;       // time when last state arrived; used to animate the progress bar.
let lastArtId = null;     // thumbnail artwork for the background display.
let lastErrorTime = null; // time when last error occurred.

// ------------------------------------------------------------------ //
// Helpers
// ------------------------------------------------------------------ //

function formatTime(seconds) {
  // Parse a time in seconds to hours:minutes:seconds for nicer display.
  if (seconds == null || !isFinite(seconds)) return '0:00';
  seconds = Math.max(0, Math.floor(seconds));
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = String(seconds % 60).padStart(2, '0');
  return h > 0 ? `${h}:${String(m).padStart(2, '0')}:${s}` : `${m}:${s}`;
}

function thumbnail(ytid, size = 'hqdefault') {
  // Get thumbnail image from a given youtube ID.
  return `https://i.ytimg.com/vi/${encodeURIComponent(ytid)}/${size}.jpg`;
}

let toastTimer = null;
function toast(message) {
  // Display a short message for a limited amount of time.
  const el = $('toast');
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 4000);
}

async function post(path, body = {}) {
  // Make a POST request to the server.
  try {
    const response = await fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (!response.ok) toast('Command failed');
  } catch (err) {
    toast('Could not reach Muse');
  }
}

function makeItem(track, onClick, subText = null) {
  // Make one row in the queue, results or library list.
  // The second line shows subText, or else the duration (if known).
  // Built with textContent (not innerHTML) so titles can't inject markup.
  const li = document.createElement('li');
  li.className = 'item';
  const img = document.createElement('img');
  img.src = thumbnail(track.ytid, 'mqdefault');
  img.alt = '';
  img.loading = 'lazy';
  const text = document.createElement('div');
  text.className = 'text';
  const name = document.createElement('div');
  name.className = 'name';
  name.textContent = track.title;
  const sub = document.createElement('div');
  sub.className = 'sub';
  sub.textContent = subText ?? (track.duration != null ? formatTime(track.duration) : '');
  text.append(name, sub);
  li.append(img, text);
  if (onClick) {
    li.classList.add('clickable');
    li.tabIndex = 0;
    li.addEventListener('click', onClick);
    li.addEventListener('keydown', (e) => { if (e.key === 'Enter') onClick(); });
  }
  return li;
}

// ------------------------------------------------------------------ //
// Rendering
// ------------------------------------------------------------------ //

function render(state) {
  // Main entry point for rendering the full page from a given state.

  // get some basic info from the provided state.
  const track = state.track;
  const playing = state.state === 'PLAYING';
  const paused = state.state === 'PAUSED';
  // mpv only reports a position once the file is actually loaded,
  // so a playing track without a position is still loading
  // (this can take several seconds for long files)
  const loading = state.state === 'LOADING' || (playing && state.position == null);

  // title and status line
  $('title').textContent = track ? track.title : 'Nothing playing';
  $('status').textContent =
    loading ? 'Loading…' :
    paused ? 'Paused' :
    playing ? 'Playing' :
    state.fetching ? 'Fetching recommendations…' :
    'Search for a song to start';
  document.title = track ? `${track.title} · Muse` : 'Muse';

  // artwork and blurred background, only updated when the track changes
  const artId = track ? track.ytid : null;
  if (artId !== lastArtId) {
    lastArtId = artId;
    const art = $('art');
    const backdrop = $('backdrop');
    if (artId) {
      art.src = thumbnail(artId);
      art.hidden = false;
      backdrop.style.backgroundImage = `url("${thumbnail(artId)}")`;
      backdrop.classList.add('visible');
    } else {
      art.hidden = true;
      backdrop.classList.remove('visible');
    }
  }
  $('art-wrap').classList.toggle('paused', paused);
  $('art-wrap').classList.toggle('loading', loading);

  // buttons
  // (note: the icons are <svg> elements, which lack the .hidden property
  //  of html elements, so the attribute is set directly instead)
  $('icon-play').toggleAttribute('hidden', playing);
  $('icon-pause').toggleAttribute('hidden', !playing);
  $('btn-toggle').disabled = !(playing || paused);
  $('btn-prev').disabled = !track && state.trackidx <= 0;
  $('btn-next').disabled = state.trackidx >= tracklist.length - 1 && !state.fetching;
  $('btn-save').disabled = !track;
  $('btn-save').classList.toggle('saved', !!state.in_library);
  const saveLabel = state.in_library ? 'In library (edit tags)' : 'Add to library';
  $('btn-save').setAttribute('aria-label', saveLabel);
  $('btn-save').title = saveLabel;

  // error notifications
  if (state.error && state.error.time !== lastErrorTime) {
    if (lastErrorTime !== null || Date.now() / 1000 - state.error.time < 10) toast(state.error.message);
    lastErrorTime = state.error.time;
  }
}

function renderQueue(state) {
  const queue = $('queue');
  queue.replaceChildren();
  const upcoming = tracklist.slice(state.trackidx + 1);
  for (const track of upcoming) {
    // every queue item gets a box; added by a user (search or library) or automatically (radio)
    const item = makeItem(track, null);
    item.classList.add('queued', track.origin === 'radio' ? 'auto' : 'manual');
    queue.append(item);
  }
  $('queue-head').hidden = upcoming.length === 0;
}

// Progress bar, animated between server updates.
function renderProgress() {
  if (latest) {
    let position = latest.position;
    if (position != null && latest.state === 'PLAYING') {
      position += (performance.now() - receivedAt) / 1000;
    }
    const duration = latest.duration;
    if (duration && position != null) position = Math.min(position, duration);
    $('pos').textContent = formatTime(position);
    $('dur').textContent = formatTime(duration);
    const fraction = duration && position != null ? position / duration : 0;
    $('bar-fill').style.width = `${(fraction * 100).toFixed(2)}%`;
  }
  requestAnimationFrame(renderProgress);
}

// ------------------------------------------------------------------ //
// Live updates from the server
// ------------------------------------------------------------------ //

function connect() {
  const events = new EventSource('/api/events');
  events.onopen = () => { $('offline').hidden = true; };
  events.onerror = () => { $('offline').hidden = false; }; // EventSource reconnects by itself
  events.onmessage = (message) => {
    const state = JSON.parse(message.data);
    latest = state;
    receivedAt = performance.now();
    if (state.tracklist) tracklist = state.tracklist;
    render(state);
    if (state.tracklist) renderQueue(state);
  };
}

// ------------------------------------------------------------------ //
// Search
// ------------------------------------------------------------------ //

async function runSearch(query) {
  const results = $('results');
  $('results-panel').hidden = false;
  $('queue-panel').hidden = true;
  results.replaceChildren();
  const hint = document.createElement('p');
  hint.className = 'hint';
  hint.textContent = 'Searching…';
  results.append(hint);

  try {
    const response = await fetch(`/api/search?q=${encodeURIComponent(query)}`);
    const data = await response.json();
    results.replaceChildren();
    if (!response.ok) { hint.textContent = 'Search failed.'; results.append(hint); return; }
    if (data.length === 0) { hint.textContent = 'No results.'; results.append(hint); return; }
    for (const result of data) {
      results.append(makeItem(result, () => openResultMenu(result)));
    }
  } catch (err) {
    hint.textContent = 'Could not reach Muse.';
    results.replaceChildren(hint);
  }
}

// Menu for a search result: play it right away (replacing the upcoming
// tracks, as before), or add it to the queue in one of three places.
// Every option goes back to the queue view (like the results' Close button).
let menuResult = null;

function openResultMenu(result) {
  menuResult = result;
  $('result-menu-title').textContent = result.title;
  $('result-menu').hidden = false;
}

function closeResultMenu() { $('result-menu').hidden = true; }

const QUEUE_MESSAGES = {
  'end': 'Added to the end of the queue',
  'next': 'Plays next',
  'before-radio': 'Added before the radio songs',
};

async function resultAction(action) {
  const result = menuResult;
  closeResultMenu();
  if (!result) return;
  closeResults();
  $('search-input').blur();
  if (action === 'play') {
    post('/api/play', { ytid: result.ytid });
    $('search-input').value = '';
    return;
  }
  try {
    const response = await fetch('/api/queue', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ytid: result.ytid, where: action }),
    });
    toast(response.ok ? QUEUE_MESSAGES[action] : 'Could not add to the queue');
  } catch (err) {
    toast('Could not reach Muse');
  }
}

function closeResults() {
  $('results-panel').hidden = true;
  $('queue-panel').hidden = false;
}

// ------------------------------------------------------------------ //
// Connecting other devices
// ------------------------------------------------------------------ //

// Ask the server whether other devices can connect, and if so,
// show the button that opens the QR code.
async function setupConnect() {
  try {
    const info = await (await fetch('/api/connect')).json();
    if (!info.url) return; // server only listens on this machine
    $('connect-url').textContent = info.url;
    if (info.qr) $('connect-qr').src = '/api/qr.svg';
    else $('connect-qr').hidden = true;
    $('btn-connect').hidden = false;
  } catch (err) { /* not essential, ignore */ }
}

function openConnect() { $('connect-dialog').hidden = false; }
function closeConnect() { $('connect-dialog').hidden = true; }

// ------------------------------------------------------------------ //
// Library of saved songs
// ------------------------------------------------------------------ //

// The library is fetched from the server each time the dialog opens
// (it is small, and this way it is always up to date).
// Filtering by tag is done here in the page; the server repeats the same
// selection when "Play selection" is pressed, so only the tag is sent back.
let library = { songs: [], tags: {} };
let libraryTag = '';         // selected tag ('' means all songs)
let librarySelected = null;  // youtube id of the selected song, or null

async function openLibrary() {
  $('library-dialog').hidden = false;
  showLibraryHint('Loading…');
  try {
    library = await (await fetch('/api/library')).json();
  } catch (err) {
    showLibraryHint('Could not reach Muse.');
    return;
  }
  // keep the previous tag if it still exists
  if (!(libraryTag in library.tags)) libraryTag = '';
  renderLibraryTags();
  renderLibrary();
}

function closeLibrary() { $('library-dialog').hidden = true; }

function showLibraryHint(text) {
  const hint = document.createElement('p');
  hint.className = 'hint';
  hint.textContent = text;
  $('library-list').replaceChildren(hint);
}

// Fill the tag drop-down: "All songs", then all tags alphabetically, with counts.
function renderLibraryTags() {
  const select = $('library-tag');
  select.replaceChildren();
  const all = new Option(`All songs (${library.songs.length})`, '');
  select.append(all);
  for (const tag of Object.keys(library.tags).sort()) {
    select.append(new Option(`${tag} (${library.tags[tag]})`, tag));
  }
  select.value = libraryTag;
}

function filteredSongs() {
  if (!libraryTag) return library.songs;
  return library.songs.filter((song) => song.tags.includes(libraryTag));
}

function renderLibrary() {
  const songs = filteredSongs();
  // forget the selected song if it is no longer shown
  if (!songs.some((song) => song.ytid === librarySelected)) librarySelected = null;

  const list = $('library-list');
  if (library.songs.length === 0) showLibraryHint('No saved songs yet.');
  else {
    list.replaceChildren();
    for (const song of songs) {
      // tapping a song selects it (or deselects it when tapped again)
      const item = makeItem(song, () => {
        librarySelected = librarySelected === song.ytid ? null : song.ytid;
        renderLibrary();
      }, song.tags.join(' · '));
      item.classList.toggle('selected', song.ytid === librarySelected);
      list.append(item);
    }
  }

  $('library-play-song').disabled = librarySelected === null;
  $('library-play-selection').disabled = songs.length === 0;
  $('library-play-selection').textContent = `Play selection (${songs.length})`;
}

async function playLibrarySong() {
  if (librarySelected === null) return;
  closeLibrary();
  await post('/api/library/play-song', { ytid: librarySelected });
}

async function playLibrarySelection() {
  closeLibrary();
  await post('/api/library/play-selection', { tag: libraryTag || null });
}

// ------------------------------------------------------------------ //
// Adding the current song to the library (or changing its tags)
// ------------------------------------------------------------------ //

// The song is fixed when the dialog opens, so it does not change
// under the user's hands if the track ends in the meantime.
let saveYtid = null;        // youtube id of the song being edited
let saveOriginal = null;    // its tags when the dialog opened (null if not in the library)
let saveTags = [];          // all existing tags in the library, to choose from
let saveSelected = new Set();
let saveOriginalTitle = '';  // title when the dialog opened (library title, or YouTube title)

// Same clean-up as the library does (lowercase, no whitespace, and none of
// the characters ( ) & | ! that are used in selection strings),
// so typed tags are compared correctly with existing ones.
function cleanTag(tag) { return tag.replace(/[\s()&|!]/g, '').toLowerCase(); }

function newTags() {
  return $('save-new-tags').value.split(',').map(cleanTag).filter((tag) => tag);
}

async function openSave() {
  const track = latest && latest.track;
  if (!track) return;
  saveYtid = track.ytid;
  $('save-name').value = track.title;
  $('save-status').textContent = 'Loading…';
  $('save-tags').replaceChildren();
  $('save-new-tags').value = '';
  $('save-submit').disabled = true;
  $('save-remove').hidden = true;
  disarmRemove();
  $('save-dialog').hidden = false;

  let info;
  try {
    info = await (await fetch(`/api/library/song?ytid=${encodeURIComponent(saveYtid)}`)).json();
  } catch (err) {
    $('save-status').textContent = 'Could not reach Muse.';
    return;
  }
  saveOriginal = info.in_library ? info.tags : null;
  saveOriginalTitle = info.in_library ? info.title : track.title;
  $('save-name').value = saveOriginalTitle;
  saveSelected = new Set(info.tags);
  saveTags = Object.keys(info.all_tags).sort();
  $('save-title').textContent = info.in_library ? 'Edit in library' : 'Add to library';
  $('save-status').textContent = info.in_library ? `In your library (added ${info.date})` : 'Not in your library yet';
  $('save-submit').textContent = info.in_library ? 'Save modifications' : 'Add song';
  $('save-remove').hidden = !info.in_library;
  renderSaveTags();
}

function closeSave() { $('save-dialog').hidden = true; }

// One toggle button ("chip") per existing tag; selected ones are highlighted.
function renderSaveTags() {
  const box = $('save-tags');
  box.replaceChildren();
  if (saveTags.length === 0) {
    const hint = document.createElement('p');
    hint.className = 'hint';
    hint.textContent = 'No tags yet; add new ones below.';
    box.append(hint);
  }
  for (const tag of saveTags) {
    const chip = document.createElement('button');
    chip.type = 'button';
    chip.className = 'chip';
    chip.textContent = tag;
    chip.setAttribute('aria-pressed', saveSelected.has(tag));
    chip.addEventListener('click', () => {
      if (saveSelected.has(tag)) saveSelected.delete(tag);
      else saveSelected.add(tag);
      chip.setAttribute('aria-pressed', saveSelected.has(tag));
      updateSaveButton();
    });
    box.append(chip);
  }
  updateSaveButton();
}

function chosenTags() { return [...new Set([...saveSelected, ...newTags()])].sort(); }

// "Add song" is always possible; "Save modifications" only if something changed.
// An empty title is not allowed.
function chosenTitle() { return $('save-name').value.trim().replace(/\s+/g, ' '); }

function updateSaveButton() {
  if (!chosenTitle()) { $('save-submit').disabled = true; return; }
  if (saveOriginal === null) { $('save-submit').disabled = false; return; }
  const sameTags = chosenTags().join(',') === [...saveOriginal].sort().join(',');
  const sameTitle = chosenTitle() === saveOriginalTitle;
  $('save-submit').disabled = sameTags && sameTitle;
}

// Removing takes two taps: the first one only changes the button
// into a confirmation, which resets itself after a few seconds.
let removeArmed = false;
let removeTimer = null;

function disarmRemove() {
  removeArmed = false;
  clearTimeout(removeTimer);
  $('save-remove').classList.remove('armed');
  $('save-remove').textContent = 'Remove from library';
}

async function removeSong() {
  if (!removeArmed) {
    removeArmed = true;
    $('save-remove').classList.add('armed');
    $('save-remove').textContent = 'Tap again to remove';
    removeTimer = setTimeout(disarmRemove, 3000);
    return;
  }
  disarmRemove();
  try {
    const response = await fetch('/api/library/remove', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ytid: saveYtid }),
    });
    const data = await response.json();
    if (!response.ok) { toast(data.error ? `Not removed: ${data.error}` : 'Not removed'); return; }
    closeSave();
    toast('Removed from library');
  } catch (err) {
    toast('Could not reach Muse');
  }
}

async function submitSave() {
  if ($('save-submit').disabled) return;
  $('save-submit').disabled = true;
  try {
    const response = await fetch('/api/library/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ytid: saveYtid, title: chosenTitle(), tags: chosenTags() }),
    });
    const data = await response.json();
    if (!response.ok) {
      toast(data.error ? `Not saved: ${data.error}` : 'Not saved');
      $('save-submit').disabled = false;
      return;
    }
    closeSave();
    toast(data.result === 'added' ? 'Added to library' : 'Library updated');
  } catch (err) {
    toast('Could not reach Muse');
    $('save-submit').disabled = false;
  }
}

// ------------------------------------------------------------------ //
// Wiring
// ------------------------------------------------------------------ //

$('btn-library').addEventListener('click', openLibrary);
$('library-close').addEventListener('click', closeLibrary);
$('library-dialog').addEventListener('click', (e) => { if (e.target === e.currentTarget) closeLibrary(); });
$('library-tag').addEventListener('change', (e) => { libraryTag = e.target.value; renderLibrary(); });
$('library-play-song').addEventListener('click', playLibrarySong);
$('library-play-selection').addEventListener('click', playLibrarySelection);

for (const button of document.querySelectorAll('#result-menu .menu-btn')) {
  button.addEventListener('click', () => resultAction(button.dataset.action));
}
$('result-menu-cancel').addEventListener('click', closeResultMenu);
$('result-menu').addEventListener('click', (e) => { if (e.target === e.currentTarget) closeResultMenu(); });

$('btn-save').addEventListener('click', openSave);
$('save-close').addEventListener('click', closeSave);
$('save-dialog').addEventListener('click', (e) => { if (e.target === e.currentTarget) closeSave(); });
$('save-new-tags').addEventListener('input', updateSaveButton);
$('save-name').addEventListener('input', updateSaveButton);
$('save-name').addEventListener('keydown', (e) => { if (e.key === 'Enter') submitSave(); });
$('save-new-tags').addEventListener('keydown', (e) => { if (e.key === 'Enter') submitSave(); });
$('save-submit').addEventListener('click', submitSave);
$('save-remove').addEventListener('click', removeSong);

$('btn-connect').addEventListener('click', openConnect);
$('connect-close').addEventListener('click', closeConnect);
// clicking next to the dialog also closes it
$('connect-dialog').addEventListener('click', (e) => { if (e.target === e.currentTarget) closeConnect(); });

$('btn-toggle').addEventListener('click', () => post('/api/toggle'));
$('btn-next').addEventListener('click', () => post('/api/next'));
$('btn-prev').addEventListener('click', () => post('/api/previous'));
$('results-close').addEventListener('click', closeResults);
$('search-form').addEventListener('submit', (e) => {
  e.preventDefault();
  const query = $('search-input').value.trim();
  if (query) runSearch(query);
});

// keyboard shortcuts (when not typing in the search box)
document.addEventListener('keydown', (e) => {
  // while a pop-up is open: Escape closes it, other shortcuts are off
  if (!$('connect-dialog').hidden) { if (e.key === 'Escape') closeConnect(); return; }
  if (!$('library-dialog').hidden) { if (e.key === 'Escape') closeLibrary(); return; }
  if (!$('save-dialog').hidden) { if (e.key === 'Escape') closeSave(); return; }
  if (!$('result-menu').hidden) { if (e.key === 'Escape') closeResultMenu(); return; }
  if (e.target.tagName === 'INPUT') {
    if (e.key === 'Escape') { e.target.blur(); closeResults(); }
    return;
  }
  if (e.key === ' ') { e.preventDefault(); post('/api/toggle'); }
  else if (e.key === 'ArrowRight') post('/api/next');
  else if (e.key === 'ArrowLeft') post('/api/previous');
  else if (e.key === '/') { e.preventDefault(); $('search-input').focus(); }
});

// ------------------------------------------------------------------ //
// One tab per browser
// ------------------------------------------------------------------ //

// When Muse is started again while it is already running (e.g. by tapping
// the desktop icon again), it opens a new tab. That new tab tells older Muse
// tabs in the same browser to close, so only one remains.
// Notes:
// - BroadcastChannel lets tabs of the same site in the same browser talk to
//   each other; tabs on other devices (e.g. phones) are not affected.
// - browsers only let a page close itself in some cases (e.g. a tab opened
//   directly on this page, without browsing history); otherwise the old
//   tab simply stays open, which is harmless.
function setupSingleTab() {
  try {
    const channel = new BroadcastChannel('muse-tabs');
    channel.onmessage = (message) => { if (message.data === 'new-tab') window.close(); };
    channel.postMessage('new-tab'); // not received by this tab itself
  } catch (err) { /* very old browser, ignore */ }
}

setupSingleTab();
connect();
setupConnect();
requestAnimationFrame(renderProgress);
