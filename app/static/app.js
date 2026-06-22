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
  if (!odds) return `<span class="odd-pill">Sin cuotas</span>`;

  const labels = [
    ["team_a_win", "1"],
    ["draw", "X"],
    ["team_b_win", "2"],
    ["over_25", "Over"],
    ["under_25", "Under"]
  ];

  return labels
    .filter(([key]) => odds[key])
    .map(([key, label]) => `<span class="odd-pill">${label}: ${odds[key]}</span>`)
    .join("");
}

function renderMatches(matches) {
  const query = searchInput.value.trim().toLowerCase();
  const filtered = matches.filter(match =>
    `${match.team_a} ${match.team_b} ${match.team_a_code} ${match.team_b_code}`.toLowerCase().includes(query)
  );

  if (!filtered.length) {
    matchesList.innerHTML = `<div class="error">No hay partidos para esa búsqueda.</div>`;
    return;
  }

  matchesList.innerHTML = filtered.map(match => `
    <article class="match-row">
      <div class="match-main">
        <div class="team-line">
          <span class="team-flag">${match.team_a_flag || "🏳️"}</span>
          <span class="team-code">${match.team_a_code}</span>
          <span class="team-name">${match.team_a}</span>
        </div>

        <div class="vs-chip">VS</div>

        <div class="team-line">
          <span class="team-flag">${match.team_b_flag || "🏳️"}</span>
          <span class="team-code">${match.team_b_code}</span>
          <span class="team-name">${match.team_b}</span>
        </div>

        <div class="match-date">${fmtDate(match.commence_time)}</div>
        <div class="odds-row">${oddsPills(match.odds)}</div>
      </div>

      <div class="match-action">
        <button class="secondary" onclick="analyzeMatch('${match.id}')">Analizar</button>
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
  matchesList.innerHTML = `<div class="match-row">Cargando partidos...</div>`;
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

  emptyState.classList.add("hidden");
  resultContent.classList.remove("hidden");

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
    summaryText.innerHTML = `<span class="error">Error analizando: ${error}</span>`;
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
    recommendations.innerHTML = `<div class="recommendation">No hay apuestas con valor claro según el filtro actual.</div>`;
  } else {
    recommendations.innerHTML = short.recomendaciones.map(rec => `
      <article class="recommendation">
        <span>Opción con valor</span>
        <strong>${rec.mercado}</strong>
        <div class="rec-meta">
          <span class="tag">Prob. ${rec.probabilidad_modelo}%</span>
          <span class="tag">Cuota ${rec.cuota}</span>
          <span class="tag">EV ${rec.valor_esperado}%</span>
          <span class="tag">${rec.fuerza}</span>
          <span class="tag">Confianza ${rec.confianza}</span>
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
    <div class="prob-row">
      <div class="prob-head">
        <span>${probLabels[key] || key}</span>
        <strong>${value.percentage}%</strong>
      </div>
      <div class="bar"><div style="width:${Math.min(value.percentage, 100)}%"></div></div>
    </div>
  `).join("");
}

async function loadRanking() {
  rankingList.innerHTML = `<div class="ranking-card">Calculando ranking...</div>`;

  const response = await fetch("/api/value-ranking");
  const data = await response.json();

  if (!data.ranking.length) {
    rankingList.innerHTML = `<div class="error">No hay oportunidades que superen el EV mínimo actual (${data.min_value_ev_percentage}%).</div>`;
    return;
  }

  rankingList.innerHTML = data.ranking.map((item, index) => `
    <article class="ranking-card">
      <div class="rank-number">#${index + 1}</div>
      <div class="ranking-main">
        <strong>${item.team_a_flag || ""} ${item.team_a} vs ${item.team_b} ${item.team_b_flag || ""}</strong>
        <p>${item.mercado} · Prob. ${item.probabilidad_modelo}% · Cuota ${item.cuota} · ${fmtDate(item.commence_time)}</p>
      </div>
      <div class="ranking-value">
        <div class="ev">+${item.valor_esperado}%</div>
        <span class="tag">${item.fuerza}</span>
      </div>
    </article>
  `).join("");
}

function saveHistory(data, match) {
  const history = JSON.parse(localStorage.getItem("predictionHistory") || "[]");

  history.unshift({
    date: new Date().toISOString(),
    match: data.short.partido,
    flag_a: match?.team_a_flag || "",
    flag_b: match?.team_b_flag || "",
    resumen: data.short.resumen,
    recomendacion: data.short.recomendaciones[0]?.mercado || "Sin valor claro",
    ev: data.short.recomendaciones[0]?.valor_esperado || null
  });

  localStorage.setItem("predictionHistory", JSON.stringify(history.slice(0, 20)));
  renderHistory();
}

function renderHistory() {
  const history = JSON.parse(localStorage.getItem("predictionHistory") || "[]");

  if (!history.length) {
    historyList.innerHTML = `<div class="error">Todavía no has analizado partidos.</div>`;
    return;
  }

  historyList.innerHTML = history.map((item, index) => `
    <article class="ranking-card">
      <div class="rank-number">${index + 1}</div>
      <div class="ranking-main">
        <strong>${item.flag_a || ""} ${item.match} ${item.flag_b || ""}</strong>
        <p>${item.resumen}</p>
      </div>
      <div class="ranking-value">
        <div class="ev">${item.ev ? `+${item.ev}%` : "—"}</div>
        <span class="tag">${new Date(item.date).toLocaleString("es-ES")}</span>
      </div>
    </article>
  `).join("");
}

document.querySelectorAll(".tab").forEach(button => {
  button.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach(tab => tab.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach(panel => panel.classList.remove("active-panel"));

    button.classList.add("active");
    document.getElementById(`${button.dataset.tab}Tab`).classList.add("active-panel");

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
  localStorage.removeItem("predictionHistory");
  renderHistory();
});

loadMatches();
renderHistory();
