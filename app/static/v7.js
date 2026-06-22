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
  if (!odds) return `<span class="v7-pill">Sin cuotas</span>`;

  const labels = [
    ["team_a_win", "1"],
    ["draw", "X"],
    ["team_b_win", "2"],
    ["over_25", "Over 2.5"],
    ["under_25", "Under 2.5"]
  ];

  return labels
    .filter(([key]) => odds[key])
    .map(([key, label]) => `<span class="v7-pill">${label}: ${odds[key]}</span>`)
    .join("");
}

function renderMatches(matches) {
  const query = searchInput.value.trim().toLowerCase();

  const filtered = matches.filter(match =>
    `${match.team_a} ${match.team_b} ${match.team_a_code} ${match.team_b_code}`.toLowerCase().includes(query)
  );

  if (!filtered.length) {
    matchesList.innerHTML = `<div class="v7-error">No hay partidos para esa búsqueda.</div>`;
    return;
  }

  matchesList.innerHTML = filtered.map(match => `
    <article class="v7-match-item">
      <div class="v7-match-title-row">
        <span class="v7-flag">${match.team_a_flag || match.team_a_code}</span>
        <span class="v7-team-name">${match.team_a}</span>
        <span class="v7-vs-text">VS</span>
        <span class="v7-team-name">${match.team_b}</span>
        <span class="v7-flag">${match.team_b_flag || match.team_b_code}</span>
      </div>

      <div class="v7-match-meta">
        ${match.team_a_code} - ${match.team_b_code} · ${fmtDate(match.commence_time)}
      </div>

      <div class="v7-odds-row">
        ${oddsPills(match.odds)}
      </div>

      <div class="v7-match-bottom">
        <button class="v7-btn v7-btn-secondary" onclick="analyzeMatch('${match.id}')">Analizar</button>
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
  matchesList.innerHTML = `<div class="v7-match-item">Cargando partidos...</div>`;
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

  emptyState.classList.add("v7-hidden");
  resultContent.classList.remove("v7-hidden");

  matchTitle.textContent = `${match.team_a_flag || ""} ${match.team_a} vs ${match.team_b} ${match.team_b_flag || ""}`;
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
    summaryText.innerHTML = `<span class="v7-error">Error analizando: ${error}</span>`;
    return;
  }

  const data = await response.json();
  renderResult(data, match);
  saveHistory(data, match);
}

function renderResult(data, match) {
  const short = data.short;
  const full = data.full;

  matchTitle.textContent = `${match?.team_a_flag || full.teams.team_a.flag || ""} ${short.partido} ${match?.team_b_flag || full.teams.team_b.flag || ""}`;
  summaryText.textContent = short.resumen;

  bestPrediction.textContent = short.pronostico_mas_probable.mercado;
  bestPredictionMeta.textContent =
    `${short.pronostico_mas_probable.probabilidad}% · cuota justa ${short.pronostico_mas_probable.cuota_justa}`;

  bestScore.textContent = short.marcador_mas_probable.score;
  bestScoreMeta.textContent = `${short.marcador_mas_probable.percentage}%`;

  if (!short.recomendaciones.length) {
    recommendations.innerHTML = `<div class="v7-recommendation">No hay apuestas con valor claro según el filtro actual.</div>`;
  } else {
    recommendations.innerHTML = short.recomendaciones.map(rec => `
      <article class="v7-recommendation">
        <span>Opción con valor</span>
        <strong>${rec.mercado}</strong>
        <div class="v7-rec-tags">
          <span class="v7-tag">Prob. ${rec.probabilidad_modelo}%</span>
          <span class="v7-tag">Cuota ${rec.cuota}</span>
          <span class="v7-tag">EV ${rec.valor_esperado}%</span>
          <span class="v7-tag">${rec.fuerza}</span>
          <span class="v7-tag">Confianza ${rec.confianza}</span>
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
    <div class="v7-prob-row">
      <div class="v7-prob-head">
        <span>${probLabels[key] || key}</span>
        <strong>${value.percentage}%</strong>
      </div>
      <div class="v7-bar">
        <div class="v7-bar-inner" style="width:${Math.min(value.percentage, 100)}%"></div>
      </div>
    </div>
  `).join("");
}

async function loadRanking() {
  rankingList.innerHTML = `<div class="v7-ranking-item">Calculando ranking...</div>`;

  const response = await fetch("/api/value-ranking");
  const data = await response.json();

  if (!data.ranking.length) {
    rankingList.innerHTML = `<div class="v7-error">No hay oportunidades que superen el EV mínimo actual (${data.min_value_ev_percentage}%).</div>`;
    return;
  }

  rankingList.innerHTML = data.ranking.map((item, index) => `
    <article class="v7-ranking-item">
      <div class="v7-rank-number">#${index + 1}</div>
      <div class="v7-ranking-main">
        <strong>${item.team_a_flag || ""} ${item.team_a} vs ${item.team_b} ${item.team_b_flag || ""}</strong>
        <p>${item.mercado} · Prob. ${item.probabilidad_modelo}% · Cuota ${item.cuota} · ${fmtDate(item.commence_time)}</p>
      </div>
      <div class="v7-ranking-value">
        <div class="v7-ev">+${item.valor_esperado}%</div>
        <span class="v7-tag">${item.fuerza}</span>
      </div>
    </article>
  `).join("");
}

function saveHistory(data, match) {
  const history = JSON.parse(localStorage.getItem("predictionHistoryV7") || "[]");

  history.unshift({
    date: new Date().toISOString(),
    match: data.short.partido,
    flag_a: match?.team_a_flag || "",
    flag_b: match?.team_b_flag || "",
    resumen: data.short.resumen,
    recomendacion: data.short.recomendaciones[0]?.mercado || "Sin valor claro",
    ev: data.short.recomendaciones[0]?.valor_esperado || null
  });

  localStorage.setItem("predictionHistoryV7", JSON.stringify(history.slice(0, 20)));
  renderHistory();
}

function renderHistory() {
  const history = JSON.parse(localStorage.getItem("predictionHistoryV7") || "[]");

  if (!history.length) {
    historyList.innerHTML = `<div class="v7-error">Todavía no has analizado partidos.</div>`;
    return;
  }

  historyList.innerHTML = history.map((item, index) => `
    <article class="v7-ranking-item">
      <div class="v7-rank-number">${index + 1}</div>
      <div class="v7-ranking-main">
        <strong>${item.flag_a || ""} ${item.match} ${item.flag_b || ""}</strong>
        <p>${item.resumen}</p>
      </div>
      <div class="v7-ranking-value">
        <div class="v7-ev">${item.ev ? `+${item.ev}%` : "—"}</div>
        <span class="v7-tag">${new Date(item.date).toLocaleString("es-ES")}</span>
      </div>
    </article>
  `).join("");
}

document.querySelectorAll(".v7-tab").forEach(button => {
  button.addEventListener("click", () => {
    document.querySelectorAll(".v7-tab").forEach(tab => tab.classList.remove("v7-tab-active"));
    document.querySelectorAll(".v7-tab-panel").forEach(panel => panel.classList.remove("v7-tab-panel-active"));

    button.classList.add("v7-tab-active");

    const panelId = `${button.dataset.tab}Panel`;
    document.getElementById(panelId).classList.add("v7-tab-panel-active");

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
  localStorage.removeItem("predictionHistoryV7");
  renderHistory();
});

loadMatches();
renderHistory();
