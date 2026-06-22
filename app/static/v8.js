const matchesList = document.getElementById("matchesList");
const refreshBtn = document.getElementById("refreshBtn");
const rankingBtn = document.getElementById("rankingBtn");
const statusText = document.getElementById("statusText");
const sourceText = document.getElementById("sourceText");
const evText = document.getElementById("evText");
const searchInput = document.getElementById("searchInput");

const emptyState = document.getElementById("emptyState");
const resultContent = document.getElementById("resultContent");
const matchTitle = document.getElementById("matchTitle");
const summaryText = document.getElementById("summaryText");
const bestPrediction = document.getElementById("bestPrediction");
const bestPredictionMeta = document.getElementById("bestPredictionMeta");
const bestScore = document.getElementById("bestScore");
const bestScoreMeta = document.getElementById("bestScoreMeta");
const recommendations = document.getElementById("recommendations");
const probabilities = document.getElementById("probabilities");
const rankingList = document.getElementById("rankingList");
const historyList = document.getElementById("historyList");
const clearHistoryBtn = document.getElementById("clearHistoryBtn");

let currentMatches = [];

const fifaToFlagCode = {
  ARG: "ar", AUT: "at", FRA: "fr", IRQ: "iq", NOR: "no", SEN: "sn",
  POR: "pt", UZB: "uz", ENG: "gb-eng", GHA: "gh", PAN: "pa", CRO: "hr",
  COL: "co", COD: "cd", JOR: "jo", DZA: "dz", SUI: "ch", CAN: "ca",
  BIH: "ba", QAT: "qa", SCO: "gb-sct", BRA: "br", MAR: "ma", HTI: "ht",
  CZE: "cz", MEX: "mx", RSA: "za", KOR: "kr", ECU: "ec", GER: "de",
  CUW: "cw", CIV: "ci", TUN: "tn", NED: "nl", JPN: "jp", SWE: "se",
  TUR: "tr", USA: "us", PAR: "py", AUS: "au", URU: "uy", ESP: "es",
  CPV: "cv", KSA: "sa", BEL: "be", EGY: "eg", IRI: "ir", NZL: "nz"
};

function flagHtml(code) {
  const clean = String(code || "").toUpperCase();
  const flagCode = fifaToFlagCode[clean];

  if (!flagCode) {
    return `<span class="v8-flag-fallback">${clean.slice(0, 2)}</span>`;
  }

  return `
    <img
      class="v8-flag-img"
      src="https://flagcdn.com/w80/${flagCode}.png"
      alt="${clean}"
      loading="lazy"
      onerror="this.replaceWith(Object.assign(document.createElement('span'), {className: 'v8-flag-fallback', textContent: '${clean.slice(0, 2)}'}))"
    >
  `;
}

function fmtDate(value) {
  if (!value) return "Horario no disponible";
  try {
    return new Intl.DateTimeFormat("es-ES", {
      dateStyle: "medium",
      timeStyle: "short"
    }).format(new Date(value));
  } catch {
    return value;
  }
}

function oddsPills(odds) {
  if (!odds) return `<span class="v8-pill">Sin cuotas</span>`;

  const labels = [
    ["team_a_win", "1"],
    ["draw", "X"],
    ["team_b_win", "2"],
    ["over_25", "Over 2.5"],
    ["under_25", "Under 2.5"]
  ];

  return labels
    .filter(([key]) => odds[key])
    .map(([key, label]) => `<span class="v8-pill">${label}: ${odds[key]}</span>`)
    .join("");
}

function renderMatches(matches) {
  const query = searchInput.value.trim().toLowerCase();

  const filtered = matches.filter(match =>
    `${match.team_a} ${match.team_b} ${match.team_a_code} ${match.team_b_code}`.toLowerCase().includes(query)
  );

  if (!filtered.length) {
    matchesList.innerHTML = `<div class="v8-error">No hay partidos para esa búsqueda.</div>`;
    return;
  }

  matchesList.innerHTML = filtered.map(match => `
    <article class="v8-match-item">
      <div class="v8-match-title-row">
        ${flagHtml(match.team_a_code)}
        <span class="v8-team-name left">${match.team_a}</span>
        <span class="v8-vs-text">VS</span>
        <span class="v8-team-name right">${match.team_b}</span>
        ${flagHtml(match.team_b_code)}
      </div>

      <div class="v8-match-meta">
        ${match.team_a_code} - ${match.team_b_code} · ${fmtDate(match.commence_time)}
      </div>

      <div class="v8-odds-row">
        ${oddsPills(match.odds)}
      </div>

      <div class="v8-match-bottom">
        <button class="v8-btn v8-btn-secondary" onclick="analyzeMatch('${match.id}')">Analizar</button>
      </div>
    </article>
  `).join("");
}

async function loadStatus() {
  const response = await fetch("/api/status");
  const data = await response.json();

  statusText.textContent = data.has_odds_api_key
    ? "API de cuotas conectada"
    : "Sin API key, usando ejemplos";

  evText.textContent = `${data.min_value_ev_percentage}%`;
}

async function loadMatches() {
  matchesList.innerHTML = `<div class="v8-match-item">Cargando partidos...</div>`;
  await loadStatus();

  const response = await fetch("/api/matches");
  const data = await response.json();

  sourceText.textContent = data.source;
  currentMatches = data.matches || [];
  renderMatches(currentMatches);
}

async function analyzeMatch(id) {
  const match = currentMatches.find(item => item.id === id);
  if (!match) return;

  document.querySelector('[data-tab="matches"]').click();

  emptyState.classList.add("v8-hidden");
  resultContent.classList.remove("v8-hidden");

  matchTitle.innerHTML = `${flagHtml(match.team_a_code)} ${match.team_a} vs ${match.team_b} ${flagHtml(match.team_b_code)}`;
  summaryText.textContent = "Analizando partido...";
  recommendations.innerHTML = "";
  probabilities.innerHTML = "";

  const response = await fetch("/api/analyze-match", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({
      team_a: match.team_a,
      team_b: match.team_b,
      odds: match.odds,
      use_live_odds: true
    })
  });

  if (!response.ok) {
    const error = await response.text();
    summaryText.innerHTML = `<span class="v8-error">Error analizando: ${error}</span>`;
    return;
  }

  const data = await response.json();
  renderResult(data, match);
  saveHistory(data, match);
}

function renderResult(data, match) {
  const short = data.short;
  const full = data.full;

  matchTitle.innerHTML = `${flagHtml(match.team_a_code)} ${short.partido} ${flagHtml(match.team_b_code)}`;
  summaryText.textContent = short.resumen;

  bestPrediction.textContent = short.pronostico_mas_probable.mercado;
  bestPredictionMeta.textContent =
    `${short.pronostico_mas_probable.probabilidad}% · cuota justa ${short.pronostico_mas_probable.cuota_justa}`;

  bestScore.textContent = short.marcador_mas_probable.score;
  bestScoreMeta.textContent = `${short.marcador_mas_probable.percentage}%`;

  if (!short.recomendaciones.length) {
    recommendations.innerHTML = `<div class="v8-recommendation">No hay apuestas con valor claro según el filtro actual.</div>`;
  } else {
    recommendations.innerHTML = short.recomendaciones.map(rec => `
      <article class="v8-recommendation">
        <span>Opción con valor</span>
        <strong>${rec.mercado}</strong>
        <div class="v8-rec-tags">
          <span class="v8-tag">Prob. ${rec.probabilidad_modelo}%</span>
          <span class="v8-tag">Cuota ${rec.cuota}</span>
          <span class="v8-tag">EV ${rec.valor_esperado}%</span>
          <span class="v8-tag">${rec.fuerza}</span>
          <span class="v8-tag">Confianza ${rec.confianza}</span>
        </div>
      </article>
    `).join("");
  }

  const teamA = full.teams.team_a.name;
  const teamB = full.teams.team_b.name;

  const probLabels = {
    team_a_win: `${teamA} gana`,
    draw: "Empate",
    team_b_win: `${teamB} gana`,
    over_25: "Over 2.5 goles",
    under_25: "Under 2.5 goles",
    btts: "Ambos marcan"
  };

  probabilities.innerHTML = Object.entries(full.probabilities).map(([key, value]) => `
    <div class="v8-prob-row">
      <div class="v8-prob-head">
        <span>${probLabels[key] || key}</span>
        <strong>${value.percentage}%</strong>
      </div>
      <div class="v8-bar">
        <div class="v8-bar-inner" style="width:${Math.min(value.percentage, 100)}%"></div>
      </div>
    </div>
  `).join("");
}

async function loadRanking() {
  rankingList.innerHTML = `<div class="v8-ranking-item">Calculando ranking...</div>`;

  const response = await fetch("/api/value-ranking");
  const data = await response.json();

  if (!data.ranking.length) {
    rankingList.innerHTML = `<div class="v8-error">No hay oportunidades que superen el EV mínimo actual (${data.min_value_ev_percentage}%).</div>`;
    return;
  }

  rankingList.innerHTML = data.ranking.map((item, index) => `
    <article class="v8-ranking-item">
      <div class="v8-rank-number">#${index + 1}</div>
      <div class="v8-ranking-main">
        <strong>${flagHtml(item.team_a_flag || item.team_a_code)} ${item.team_a} vs ${item.team_b} ${flagHtml(item.team_b_flag || item.team_b_code)}</strong>
        <p>${item.mercado} · Prob. ${item.probabilidad_modelo}% · Cuota ${item.cuota} · ${fmtDate(item.commence_time)}</p>
      </div>
      <div class="v8-ranking-value">
        <div class="v8-ev">+${item.valor_esperado}%</div>
        <span class="v8-tag">${item.fuerza}</span>
      </div>
    </article>
  `).join("");
}

function saveHistory(data, match) {
  const history = JSON.parse(localStorage.getItem("predictionHistoryV8") || "[]");

  history.unshift({
    date: new Date().toISOString(),
    match: data.short.partido,
    code_a: match?.team_a_code || "",
    code_b: match?.team_b_code || "",
    resumen: data.short.resumen,
    recomendacion: data.short.recomendaciones[0]?.mercado || "Sin valor claro",
    ev: data.short.recomendaciones[0]?.valor_esperado || null
  });

  localStorage.setItem("predictionHistoryV8", JSON.stringify(history.slice(0, 20)));
  renderHistory();
}

function renderHistory() {
  const history = JSON.parse(localStorage.getItem("predictionHistoryV8") || "[]");

  if (!history.length) {
    historyList.innerHTML = `<div class="v8-error">Todavía no has analizado partidos.</div>`;
    return;
  }

  historyList.innerHTML = history.map((item, index) => `
    <article class="v8-ranking-item">
      <div class="v8-rank-number">${index + 1}</div>
      <div class="v8-ranking-main">
        <strong>${flagHtml(item.code_a)} ${item.match} ${flagHtml(item.code_b)}</strong>
        <p>${item.resumen}</p>
      </div>
      <div class="v8-ranking-value">
        <div class="v8-ev">${item.ev ? `+${item.ev}%` : "—"}</div>
        <span class="v8-tag">${new Date(item.date).toLocaleString("es-ES")}</span>
      </div>
    </article>
  `).join("");
}

document.querySelectorAll(".v8-tab").forEach(button => {
  button.addEventListener("click", () => {
    document.querySelectorAll(".v8-tab").forEach(tab => tab.classList.remove("v8-tab-active"));
    document.querySelectorAll(".v8-tab-panel").forEach(panel => panel.classList.remove("v8-tab-panel-active"));

    button.classList.add("v8-tab-active");

    const panelId = `${button.dataset.tab}Panel`;
    document.getElementById(panelId).classList.add("v8-tab-panel-active");

    if (button.dataset.tab === "ranking") loadRanking();
    if (button.dataset.tab === "history") renderHistory();
  });
});

refreshBtn.addEventListener("click", () => {
  loadMatches();
  loadRanking();
});

rankingBtn.addEventListener("click", loadRanking);
searchInput.addEventListener("input", () => renderMatches(currentMatches));

clearHistoryBtn.addEventListener("click", () => {
  localStorage.removeItem("predictionHistoryV8");
  renderHistory();
});

loadMatches();
renderHistory();
