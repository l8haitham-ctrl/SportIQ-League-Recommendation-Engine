// ── UTILITY ──
function escapeHtml(str) {
  const div = document.createElement('div');
  div.textContent = str;
  return div.innerHTML;
}

// ── STATE ──
const SESSION_ID = 'sess_' + Math.random().toString(36).substr(2,9);
let allMatches = {};
let activeLeague = 'all';
let counts = { total: 0, view: 0, fav: 0 };
let recentInteractions = [];

// League color classes
const LC = {
  'Premier League': { cls: 'epl',    color: '#3B82F6', bg: 'rgba(59,130,246,0.9)' },
  'La Liga':        { cls: 'laliga', color: '#EF4444', bg: 'rgba(239,68,68,0.9)'  },
  'Ligue 1':        { cls: 'ligue1', color: '#8B5CF6', bg: 'rgba(139,92,246,0.9)' },
};

// ── UPDATE RECOMMENDATION UI ──
function updateRecoUI(data) {
  const lc = LC[data.recommendation] || { color: '#F59E0B' };
  const conf = Math.round(data.confidence * 100);

  // Banner
  const bannerLeague = document.getElementById('bannerLeague');
  bannerLeague.textContent = data.recommendation || '—';
  bannerLeague.style.color = lc.color;
  document.getElementById('bannerSub').textContent =
    `Confidence: ${conf}%  ·  ${data.source}`;

  // Banner features
  const bannerFeats = document.getElementById('bannerFeatures');
  bannerFeats.innerHTML = (data.topFeatures || [])
    .map(f => `<span class="feature-tag">${escapeHtml(f)}</span>`).join('');

  // Confidence ring
  const circumference = 163.4;
  const offset = circumference - (conf / 100) * circumference;
  document.getElementById('confCircle').style.strokeDashoffset = offset;
  document.getElementById('confCircle').style.stroke = lc.color;
  document.getElementById('confText').textContent = `${conf}%`;

  // Block
  const recoLeague = document.getElementById('recoBlockLeague');
  recoLeague.textContent = data.recommendation || '—';
  recoLeague.style.color = lc.color;

  document.getElementById('recoBlockBar').style.width = `${conf}%`;
  document.getElementById('recoBlockBar').style.background = lc.color;
  document.getElementById('recoBlockConf').textContent = `${conf}%`;
  document.getElementById('recoBlockConf').style.color = lc.color;
  document.getElementById('recoBlockSource').textContent = data.source || '';

  // Recent interactions
  const intContainer = document.getElementById('recoInteractions');
  if (recentInteractions.length === 0) {
    intContainer.innerHTML = '<div class="reco-empty">No interactions yet</div>';
  } else {
    intContainer.innerHTML = recentInteractions.slice(0, 5).map(i => {
      const c = LC[i.league] || { color: '#F59E0B' };
      return `
        <div class="reco-int-item">
          <div class="reco-int-dot" style="background:${c.color}"></div>
          <div class="reco-int-name">${escapeHtml(i.match)}</div>
          <div class="reco-int-league">${i.action === 'fav' ? '⭐' : '👁'} ${escapeHtml(i.league)}</div>
        </div>`;
    }).join('');
  }

  // Features
  const featContainer = document.getElementById('recoFeatList');
  const features = data.topFeatures || [];
  if (features.length === 0) {
    featContainer.innerHTML = '<div class="reco-empty">No data yet</div>';
  } else {
    const weights = [0.85, 0.7, 0.55, 0.4, 0.25];
    featContainer.innerHTML = features.map((f, i) => `
      <div class="reco-feat-row">
        <div class="reco-feat-label">${escapeHtml(f)}</div>
        <div class="reco-feat-bar">
          <div class="reco-feat-fill" style="width:${Math.round((weights[i]||0.2)*100)}%;background:${lc.color}"></div>
        </div>
      </div>`).join('');
  }
}

async function refreshRecommendation() {
  try {
    const res  = await fetch(`/api/recommendations/${window.SPORTIQ_USER_ID}`);
    const data = await res.json();
    updateRecoUI(data);
  } catch(e) {
    console.warn('Recommendation fetch failed:', e);
  }
}

// ── FETCH MATCHES ──
async function loadMatches() {
  try {
    const res = await fetch('/api/matches');
    allMatches = await res.json();
    document.getElementById('loadingGrid').style.display = 'none';
    renderMatches();
  } catch(e) {
    document.getElementById('loadingGrid').innerHTML =
      '<div style="color:var(--muted);font-size:13px;padding:20px">Failed to load matches. Is the Flask server running?</div>';
  }
}

// ── RENDER ──
function renderMatches() {
  const container = document.getElementById('matchesContainer');
  container.innerHTML = '';

  const leaguesToShow = activeLeague === 'all'
    ? Object.keys(allMatches)
    : [activeLeague];

  leaguesToShow.forEach(leagueName => {
    const data = allMatches[leagueName];
    if (!data) return;

    const lc = LC[leagueName];
    const block = document.createElement('div');
    block.className = 'league-block';
    block.id = `league-${leagueName.replace(/ /g, '-')}`;

    // League header
    block.innerHTML = `
      <div class="league-header">
        <div class="league-badge" style="color:${lc.color};border-color:${lc.color};background:${lc.color}18">
          ${escapeHtml(leagueName)}
        </div>
        <span class="league-country">${escapeHtml(data.country)}</span>
        <div class="sub-tabs">
          <button class="sub-tab active" style="color:${lc.color}" onclick="switchTab(this,'upcoming','${escapeHtml(leagueName)}')">Upcoming</button>
          <button class="sub-tab" style="color:${lc.color}" onclick="switchTab(this,'past','${escapeHtml(leagueName)}')">Past</button>
        </div>
      </div>
      <div class="matches-grid" id="grid-${leagueName.replace(/ /g,'-')}-upcoming">
        ${renderMatchCards(data.upcoming, leagueName, lc, false)}
      </div>
      <div class="matches-grid" id="grid-${leagueName.replace(/ /g,'-')}-past" style="display:none">
        ${renderMatchCards(data.past, leagueName, lc, true)}
      </div>
    `;
    container.appendChild(block);
  });
}

function handleBadgeError(img) {
  img.style.display = 'none';
  const placeholder = img.nextElementSibling;
  if (placeholder) {
    placeholder.style.display = 'flex';
  }
}

function renderMatchCards(events, leagueName, lc, isPast) {
  if (!events || events.length === 0) {
    return `<div style="color:var(--muted);font-size:13px;padding:16px">No matches available</div>`;
  }

  return events.map(e => {
    const homeTeam  = e.strHomeTeam || 'TBD';
    const awayTeam  = e.strAwayTeam || 'TBD';
    const date      = e.dateEvent ? new Date(e.dateEvent).toLocaleDateString('en-GB',{weekday:'short',day:'numeric',month:'short'}) : '—';
    const time      = e.strTime ? e.strTime.substr(0,5) : '';
    const homeBadge = e.strHomeTeamBadge;
    const awayBadge = e.strAwayTeamBadge;
    const homeScore = e.intHomeScore;
    const awayScore = e.intAwayScore;
    const eventId   = e.idEvent;
    const round     = e.intRound ? `Round ${e.intRound}` : 'League';

    const homeImg = homeBadge
      ? `<img class="team-badge" src="${escapeHtml(homeBadge)}/tiny" alt="${escapeHtml(homeTeam)}" onerror="handleBadgeError(this)">`
      : '';
    const awayImg = awayBadge
      ? `<img class="team-badge" src="${escapeHtml(awayBadge)}/tiny" alt="${escapeHtml(awayTeam)}" onerror="handleBadgeError(this)">`
      : '';

    const scoreOrTime = isPast && homeScore !== null && homeScore !== undefined
      ? `<div class="score-badge" style="color:${lc.color}">${escapeHtml(String(homeScore))} — ${escapeHtml(String(awayScore))}</div>`
      : `<div style="font-family:var(--mono);font-size:11px;color:var(--muted);text-align:center">${escapeHtml(time || 'TBD')}</div>`;

    const safeHome = homeTeam.replace(/'/g, "\\'");
    const safeAway = awayTeam.replace(/'/g, "\\'");
    const safeLeague = leagueName.replace(/'/g, "\\'");

    return `
    <div class="match-card ${lc.cls}" onclick="logView('${safeHome}','${safeAway}','${safeLeague}','${eventId}','${round}')">
      <div class="match-top" style="background:${lc.color}"></div>
      <div class="match-body">
        <div class="match-date">
          <span>${escapeHtml(date)}</span>
          <span class="match-importance">${escapeHtml(round)}</span>
        </div>
        <div class="match-teams">
          <div class="team-side">
            ${homeImg}
            <div class="team-badge-placeholder" style="${homeBadge ? 'display:none' : 'display:flex'}">⚽</div>
            <div class="team-name">${escapeHtml(homeTeam)}</div>
          </div>
          ${scoreOrTime}
          <div class="vs-badge">${isPast ? 'FT' : 'VS'}</div>
          <div class="team-side">
            ${awayImg}
            <div class="team-badge-placeholder" style="${awayBadge ? 'display:none' : 'display:flex'}">⚽</div>
            <div class="team-name">${escapeHtml(awayTeam)}</div>
          </div>
        </div>
        <div class="match-actions">
          <button class="btn-watch" onclick="event.stopPropagation();logView('${safeHome}','${safeAway}','${safeLeague}','${eventId}','${round}')">
            👁 Watch
          </button>
          <button class="btn-fav" style="background:${lc.color};color:#000"
            onclick="event.stopPropagation();logFav('${safeHome}','${safeAway}','${safeLeague}','${eventId}','${round}')">
            ⭐ Favourite
          </button>
        </div>
      </div>
    </div>`;
  }).join('');
}

// ── TABS ──
function filterLeague(league, btn) {
  activeLeague = league;
  document.querySelectorAll('.tab').forEach(t => {
    t.className = 'tab';
  });
  if (league === 'all') btn.className = 'tab active-all';
  else if (league === 'Premier League') btn.className = 'tab active-epl';
  else if (league === 'La Liga') btn.className = 'tab active-laliga';
  else if (league === 'Ligue 1') btn.className = 'tab active-ligue1';
  renderMatches();
}

function switchTab(btn, type, leagueName) {
  const key = leagueName.replace(/ /g, '-');
  document.getElementById(`grid-${key}-upcoming`).style.display = type === 'upcoming' ? 'grid' : 'none';
  document.getElementById(`grid-${key}-past`).style.display     = type === 'past'     ? 'grid' : 'none';
  btn.parentElement.querySelectorAll('.sub-tab').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
}

// ── EVENT LOGGING ──
async function logView(homeTeam, awayTeam, league, eventId, round) {
  await sendEvent({
    action: 'view',
    favoriteTeam: homeTeam,
    leagueCandidate: league,
    matchImportance: round.toLowerCase().includes('cup') ? 'cup' : 'league',
    matchId: eventId,
    matchName: `${homeTeam} vs ${awayTeam}`,
  }, 'view');
}

async function logFav(homeTeam, awayTeam, league, eventId, round) {
  await sendEvent({
    action: 'favourite',
    favoriteTeam: homeTeam,
    leagueCandidate: league,
    matchImportance: round.toLowerCase().includes('cup') ? 'cup' : 'league',
    matchId: eventId,
    matchName: `${homeTeam} vs ${awayTeam}`,
  }, 'fav');
}

async function sendEvent(payload, type) {
  const body = {
    ...payload,
    userId: window.SPORTIQ_USER_ID,
    sessionId: SESSION_ID,
  };

  // Track interaction locally
  recentInteractions.unshift({
    match: payload.matchName,
    league: payload.leagueCandidate,
    action: type,
  });
  if (recentInteractions.length > 10) recentInteractions.pop();

  try {
    const res = await fetch('/api/event', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (data.status === 'ok') {
      addLogEntry(data.event, data.rsyslog, type);
      showToast(type, payload.matchName, data.rsyslog);
      counts.total++;
      if (type === 'view') counts.view++;
      if (type === 'fav')  counts.fav++;
      updateCounters();
      // Auto-refresh recommendation after every interaction
      refreshRecommendation();
    }
  } catch(e) {
    addLogEntry({ error: e.message, ...payload }, '❌ Network error', 'error');
  }
}

// ── LOG PANEL ──
function addLogEntry(event, rsyslogStatus, type) {
  const feed = document.getElementById('logFeed');
  const empty = document.getElementById('emptyMsg');
  if (empty) empty.remove();

  const entry = document.createElement('div');
  entry.className = `log-entry ${type === 'fav' ? 'fav' : type === 'error' ? 'error' : ''}`;

  const now  = new Date().toLocaleTimeString();
  const json = JSON.stringify(event, null, 2)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"([^"]+)":/g, '<span class="key">"$1"</span>:')
    .replace(/: "([^"]+)"/g, ': <span class="str">"$1"</span>')
    .replace(/: (\d[\d.]*)/g, ': <span class="num">$1</span>');

  entry.innerHTML = `
    <div class="log-time">${escapeHtml(now)}</div>
    <pre class="log-json">${json}</pre>
    <div class="log-dest">📤 Rsyslog UDP :514 — ${escapeHtml(rsyslogStatus)}</div>
  `;
  feed.insertBefore(entry, feed.firstChild);
}

function updateCounters() {
  document.getElementById('totalCount').textContent = counts.total;
  document.getElementById('viewCount').textContent  = counts.view;
  document.getElementById('favCount').textContent   = counts.fav;
}

function clearLog() {
  document.getElementById('logFeed').innerHTML =
    '<div class="log-empty" id="emptyMsg">No events yet — click on any match to start logging</div>';
  counts = { total: 0, view: 0, fav: 0 };
  updateCounters();
}

// ── TOAST ──
function showToast(type, matchName, rsyslog) {
  const toast = document.getElementById('toast');
  const msg   = document.getElementById('toastMsg');
  toast.className = `toast ${type === 'fav' ? 'fav-toast' : ''}`;
  msg.innerHTML   = `${type === 'fav' ? '⭐' : '👁'} <b>${escapeHtml(matchName)}</b> — ${escapeHtml(rsyslog)}`;
  toast.classList.add('show');
  setTimeout(() => toast.classList.remove('show'), 3000);
}

// ── RECOMMENDATION MODAL ──
async function getRecommendation() {
  document.getElementById('recoModal').classList.add('open');
  document.getElementById('recoResult').innerHTML = '<div style="color:var(--muted);font-size:13px">Fetching recommendation...</div>';

  try {
    const res  = await fetch(`/api/recommendations/${window.SPORTIQ_USER_ID}`);
    const data = await res.json();
    const lc   = LC[data.recommendation] || { color: '#F59E0B' };
    const conf = Math.round(data.confidence * 100);

    document.getElementById('recoResult').innerHTML = `
      <div style="font-family:var(--mono);font-size:10px;color:var(--muted);margin-bottom:8px">RECOMMENDED LEAGUE</div>
      <div class="reco-league" style="color:${lc.color}">${escapeHtml(data.recommendation)}</div>
      <div class="reco-conf">Confidence: <b>${conf}%</b></div>
      <div style="font-size:10px;color:var(--muted);margin-top:8px;font-family:var(--mono)">${escapeHtml(data.source)}</div>
    `;
  } catch(e) {
    document.getElementById('recoResult').innerHTML = `<div style="color:var(--laliga)">Error fetching recommendation</div>`;
  }
}

function closeModal() {
  document.getElementById('recoModal').classList.remove('open');
}

document.getElementById('recoModal').addEventListener('click', e => {
  if (e.target === document.getElementById('recoModal')) closeModal();
});

// ── LEAGUE STANDINGS ──
async function loadStandings() {
  const grid = document.getElementById('standingsGrid');
  if (!grid) return;

  const leagues = Object.keys(LC);
  let html = '';

  for (const league of leagues) {
    try {
      const res = await fetch(`/api/table/${encodeURIComponent(league)}`);
      const data = await res.json();
      const rows = data.table || [];
      const lc = LC[league];

      if (rows.length === 0) continue;

      html += `
        <div class="standings-card">
          <div class="standings-card-header">
            <div class="league-dot" style="background:${lc.color}"></div>
            ${escapeHtml(league)}
          </div>
          <table class="standings-table">
            <thead>
              <tr>
                <th>#</th>
                <th>Team</th>
                <th class="stat-cell">W</th>
                <th class="stat-cell">D</th>
                <th class="stat-cell">L</th>
                <th class="pts-cell">Pts</th>
              </tr>
            </thead>
            <tbody>
              ${rows.map((r, i) => `
                <tr>
                  <td>${i + 1}</td>
                  <td>
                    <div class="team-cell">
                      ${r.strTeamBadge ? `<img src="${escapeHtml(r.strTeamBadge)}/tiny" alt="" onerror="this.style.display='none'">` : ''}
                      <span>${escapeHtml(r.strTeam || r.name || '—')}</span>
                    </div>
                  </td>
                  <td class="stat-cell">${r.intWin ?? '—'}</td>
                  <td class="stat-cell">${r.intDraw ?? '—'}</td>
                  <td class="stat-cell">${r.intLoss ?? '—'}</td>
                  <td class="pts-cell" style="color:${lc.color}">${r.intPoints ?? '—'}</td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>`;
    } catch (e) {
      console.warn(`Standings error for ${league}:`, e);
    }
  }

  grid.innerHTML = html || '<div class="standings-loading">No standings data available</div>';
}

// ── INIT ──
loadMatches();
loadStandings();
refreshRecommendation();
