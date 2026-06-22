const matchesList = document.getElementById("matchesList");
const refreshBtn = document.getElementById("refreshBtn");
const rankingBtn = document.getElementById("rankingBtn");
const searchInput = document.getElementById("searchInput");

const emptyState = document.getElementById("emptyState");
const resultContent = document.getElementById("resultContent");
const matchTitle = document.getElementById("matchTitle");
const summaryText = document.getElementById("summaryText");
const bestPrediction = document.getElementById("bestPrediction");
const bestPredictionMeta = document.getElementById("bestPredictionMeta");
const bestScore = document.getElementById("bestScore");
const bestScoreMeta = document.getElementById("bestScoreMeta");
const predictionCard = document.getElementById("predictionCard");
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
    return `<span class="v9-flag-fallback">${clean.slice(0, 2)}</span>`;
  }

  return `
    <img
      class="v9-flag-img"
      src="https://flagcdn.com/w80/${flagCode}.png"
      alt="${clean}"
      loading="lazy"
      onerror="this.replaceWith(Object.assign(document.createElement('span'), {className: 'v9-flag-fallback', textContent: '${clean.slice(0, 2)}'}))"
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
  if (!odds) return `<span class="v9-pill">Sin cuotas</span>`;

  const labels = [
    ["team_a_win", "1"],
    ["draw", "X"],
    ["team_b_win", "2"],
    ["over_25", "Over 2.5"],
    ["under_25", "Under 2.5"]
  ];

  return labels
    .filter(([key]) => odds[key])
    .map(([key, label]) => `<span class="v9-pill">${label}: ${odds[key]}</span>`)
    .join("");
}

function getProbLevelClass(prob) {
  if (prob >= 70) return "v9-level-high";
  if (prob >= 55) return "v9-level-mid";
  return "v9-level-low";
}

function getBarClass(prob) {
  if (prob >= 70) return "v9-bar-high";
  if (prob >= 55) return "v9-bar-mid";
  return "v9-bar-low";
}

function renderMatches(matches) {
  const query = searchInput.value.trim().toLowerCase();

  const filtered = matches.filter(match =>
    `${match.team_a} ${match.team_b} ${match.team_a_code} ${match.team_b_code}`.toLowerCase().includes(query)
  );

  if (!filtered.length) {
    matchesList.innerHTML = `<div class="v9-error">No hay partidos para esa búsqueda.</div>`;
    return;
  }

  matchesList.innerHTML = filtered.map(match => `
    <article class="v9-match-item">
      <div class="v9-match-title-row">
        ${flagHtml(match.team_a_code)}
        <span class="v9-team-name left">${match.team_a}</span>
        <span class="v9-vs-text">VS</span>
        <span class="v9-team-name right">${match.team_b}</span>
        ${flagHtml(match.team_b_code)}
      </div>

      <div class="v9-match-meta">
        ${match.team_a_code} - ${match.team_b_code} · ${fmtDate(match.commence_time)}
      </div>

      <div class="v9-odds-row">
        ${oddsPills(match.odds)}
      </div>

      <div class="v9-match-bottom">
        <button class="v9-btn v9-btn-secondary" onclick="analyzeMatch('${match.id}')">Analizar</button>
      </div>
    </article>
  `).join("");
}

async function loadMatches() {
  matchesList.innerHTML = `<div class="v9-match-item">Cargando partidos...</div>`;

  const response = await fetch("/api/matches");
  const data = await response.json();

  currentMatches = data.matches || [];
  renderMatches(currentMatches);
}

async function analyzeMatch(id) {
  const match = currentMatches.find(item => item.id === id);
  if (!match) return;

  document.querySelector('[data-tab="matches"]').click();

  emptyState.classList.add("v9-hidden");
  resultContent.classList.remove("v9-hidden");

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
    summaryText.innerHTML = `<span class="v9-error">Error analizando: ${error}</span>`;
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

  predictionCard.className = "v9-mini-card " + getProbLevelClass(short.pronostico_mas_probable.probabilidad);

  if (!short.recomendaciones.length) {
    recommendations.innerHTML = `<div class="v9-recommendation">No hay apuestas con valor claro según el filtro actual.</div>`;
  } else {
    recommendations.innerHTML = short.recomendaciones.map(rec => `
      <article class="v9-recommendation ${getProbLevelClass(rec.probabilidad_modelo)}">
        <span>Opción con valor</span>
        <strong>${rec.mercado}</strong>
        <div class="v9-rec-tags">
          <span class="v9-tag">Prob. <span class="v9-probability-number">${rec.probabilidad_modelo}%</span></span>
          <span class="v9-tag">Cuota ${rec.cuota}</span>
          <span class="v9-tag">EV ${rec.valor_esperado}%</span>
          <span class="v9-tag">${rec.fuerza}</span>
          <span class="v9-tag">Confianza ${rec.confianza}</span>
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
    <div class="v9-prob-row">
      <div class="v9-prob-head">
        <span>${probLabels[key] || key}</span>
        <strong class="v9-probability-number">${value.percentage}%</strong>
      </div>
      <div class="v9-bar">
        <div class="v9-bar-inner ${getBarClass(value.percentage)}" style="width:${Math.min(value.percentage, 100)}%"></div>
      </div>
    </div>
  `).join("");
}

async function loadRanking() {
  rankingList.innerHTML = `<div class="v9-ranking-item">Calculando ranking...</div>`;

  const response = await fetch("/api/value-ranking");
  const data = await response.json();

  if (!data.ranking.length) {
    rankingList.innerHTML = `<div class="v9-error">No hay oportunidades que superen el EV mínimo actual.</div>`;
    return;
  }

  rankingList.innerHTML = data.ranking.map((item, index) => `
    <article class="v9-ranking-item ${getProbLevelClass(item.probabilidad_modelo)}">
      <div class="v9-rank-number">#${index + 1}</div>
      <div class="v9-ranking-main">
        <strong>${flagHtml(item.team_a_code || "")} ${item.team_a} vs ${item.team_b} ${flagHtml(item.team_b_code || "")}</strong>
        <p>${item.mercado} · Prob. <span class="v9-probability-number">${item.probabilidad_modelo}%</span> · Cuota ${item.cuota} · ${fmtDate(item.commence_time)}</p>
      </div>
      <div class="v9-ranking-value">
        <div class="v9-ev">+${item.valor_esperado}%</div>
        <span class="v9-tag">${item.fuerza}</span>
      </div>
    </article>
  `).join("");
}

function saveHistory(data, match) {
  const history = JSON.parse(localStorage.getItem("predictionHistoryV9") || "[]");

  history.unshift({
    date: new Date().toISOString(),
    match: data.short.partido,
    code_a: match?.team_a_code || "",
    code_b: match?.team_b_code || "",
    resumen: data.short.resumen,
    recomendacion: data.short.recomendaciones[0]?.mercado || "Sin valor claro",
    ev: data.short.recomendaciones[0]?.valor_esperado || null
  });

  localStorage.setItem("predictionHistoryV9", JSON.stringify(history.slice(0, 20)));
  renderHistory();
}

function renderHistory() {
  const history = JSON.parse(localStorage.getItem("predictionHistoryV9") || "[]");

  if (!history.length) {
    historyList.innerHTML = `<div class="v9-error">Todavía no has analizado partidos.</div>`;
    return;
  }

  historyList.innerHTML = history.map((item, index) => `
    <article class="v9-ranking-item">
      <div class="v9-rank-number">${index + 1}</div>
      <div class="v9-ranking-main">
        <strong>${flagHtml(item.code_a)} ${item.match} ${flagHtml(item.code_b)}</strong>
        <p>${item.resumen}</p>
      </div>
      <div class="v9-ranking-value">
        <div class="v9-ev">${item.ev ? `+${item.ev}%` : "—"}</div>
        <span class="v9-tag">${new Date(item.date).toLocaleString("es-ES")}</span>
      </div>
    </article>
  `).join("");
}

document.querySelectorAll(".v9-tab").forEach(button => {
  button.addEventListener("click", () => {
    document.querySelectorAll(".v9-tab").forEach(tab => tab.classList.remove("v9-tab-active"));
    document.querySelectorAll(".v9-tab-panel").forEach(panel => panel.classList.remove("v9-tab-panel-active"));

    button.classList.add("v9-tab-active");

    const panelId = `${button.dataset.tab}Panel`;
    document.getElementById(panelId).classList.add("v9-tab-panel-active");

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
  localStorage.removeItem("predictionHistoryV9");
  renderHistory();
});

loadMatches();
renderHistory();
