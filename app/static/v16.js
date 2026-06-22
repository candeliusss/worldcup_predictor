const matchesList = document.getElementById("matchesList");
const refreshBtn = document.getElementById("refreshBtn");
const rankingBtn = document.getElementById("rankingBtn");
const searchInput = document.getElementById("searchInput");
const groupFilter = document.getElementById("groupFilter");
const confidenceFilter = document.getElementById("confidenceFilter");
const marketFilter = document.getElementById("marketFilter");

const matchesCount = document.getElementById("matchesCount");
const valueCount = document.getElementById("valueCount");
const bestEv = document.getElementById("bestEv");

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
const modelMetrics = document.getElementById("modelMetrics");
const advancedStatsBtn = document.getElementById("advancedStatsBtn");
const advancedStats = document.getElementById("advancedStats");
const propMarketsBtn = document.getElementById("propMarketsBtn");
const propMarkets = document.getElementById("propMarkets");
const profileUpdateStatus = document.getElementById("profileUpdateStatus");
const rankingList = document.getElementById("rankingList");
const historyList = document.getElementById("historyList");
const clearHistoryBtn = document.getElementById("clearHistoryBtn");

let currentMatches = [];
let currentRanking = [];
let currentAnalyzedMatch = null;
let teamsByName = {};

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
    return `<span class="wcp-flag-fallback">${clean.slice(0, 2)}</span>`;
  }

  return `
    <img
      class="wcp-flag-img"
      src="https://flagcdn.com/w80/${flagCode}.png"
      alt="${clean}"
      loading="lazy"
      onerror="this.replaceWith(Object.assign(document.createElement('span'), {className: 'wcp-flag-fallback', textContent: '${clean.slice(0, 2)}'}))"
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
  if (!odds) return `<span class="wcp-pill">Sin cuotas</span>`;

  const labels = [
    ["team_a_win", "1"],
    ["draw", "X"],
    ["team_b_win", "2"],
    ["over_25", "Over 2.5"],
    ["under_25", "Under 2.5"]
  ];

  return labels
    .filter(([key]) => odds[key])
    .map(([key, label]) => `<span class="wcp-pill">${label}: ${odds[key]}</span>`)
    .join("");
}

function getProbLevelClass(prob) {
  if (prob >= 70) return "wcp-level-high";
  if (prob >= 55) return "wcp-level-mid";
  return "wcp-level-low";
}

function getBarClass(prob) {
  if (prob >= 70) return "wcp-bar-high";
  if (prob >= 55) return "wcp-bar-mid";
  return "wcp-bar-low";
}

function getGroupForMatch(match) {
  const a = teamsByName[match.team_a]?.group;
  const b = teamsByName[match.team_b]?.group;
  return a && a === b ? a : (a || b || "");
}

function renderGroupOptions(teams) {
  const groups = [...new Set(teams.map(team => team.group).filter(Boolean))].sort();
  groupFilter.innerHTML = `<option value="">Todos los grupos</option>` + groups.map(group =>
    `<option value="${group}">Grupo ${group}</option>`
  ).join("");
}

function renderMatches(matches) {
  const query = searchInput.value.trim().toLowerCase();
  const group = groupFilter.value;

  const filtered = matches.filter(match => {
    const textOk = `${match.team_a} ${match.team_b} ${match.team_a_code} ${match.team_b_code}`.toLowerCase().includes(query);
    const groupOk = !group || getGroupForMatch(match) === group;
    return textOk && groupOk;
  });

  matchesCount.textContent = matches.length;

  if (!filtered.length) {
    matchesList.innerHTML = `<div class="wcp-error">No hay partidos para esa búsqueda o filtro.</div>`;
    return;
  }

  matchesList.innerHTML = filtered.map(match => {
    const group = getGroupForMatch(match);
    return `
      <article class="wcp-match-item">
        <div class="wcp-match-title-row">
          ${flagHtml(match.team_a_code)}
          <span class="wcp-team-name left">${match.team_a}</span>
          <span class="wcp-vs-text">VS</span>
          <span class="wcp-team-name right">${match.team_b}</span>
          ${flagHtml(match.team_b_code)}
        </div>

        <div class="wcp-match-meta">
          ${group ? `Grupo ${group} · ` : ""}${match.team_a_code} - ${match.team_b_code} · ${fmtDate(match.commence_time)}
        </div>

        <div class="wcp-odds-row">
          ${oddsPills(match.odds)}
        </div>

        <div class="wcp-match-bottom">
          <button class="wcp-btn wcp-btn-secondary" onclick="analyzeMatch('${match.id}')">Analizar</button>
        </div>
      </article>
    `;
  }).join("");
}

async function loadTeams() {
  const response = await fetch("/api/teams");
  const teams = await response.json();

  teamsByName = {};
  teams.forEach(team => {
    teamsByName[team.name] = team;
  });

  renderGroupOptions(teams);
}

async function loadMatches() {
  matchesList.innerHTML = `<div class="wcp-match-item">Cargando partidos...</div>`;

  await loadTeams();

  const response = await fetch("/api/matches");
  const data = await response.json();

  currentMatches = data.matches || [];
  renderMatches(currentMatches);
  loadRanking(false);
}

async function analyzeMatch(id) {
  const match = currentMatches.find(item => item.id === id);
  if (!match) return;
  currentAnalyzedMatch = match;

  document.querySelector('[data-tab="matches"]').click();

  emptyState.classList.add("wcp-hidden");
  resultContent.classList.remove("wcp-hidden");

  matchTitle.innerHTML = `${flagHtml(match.team_a_code)} ${match.team_a} vs ${match.team_b} ${flagHtml(match.team_b_code)}`;
  summaryText.textContent = "Analizando partido...";
  recommendations.innerHTML = "";
  probabilities.innerHTML = "";
  modelMetrics.innerHTML = "";
  advancedStats.innerHTML = "";
  propMarkets.innerHTML = "";
  profileUpdateStatus.innerHTML = "";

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
    summaryText.innerHTML = `<span class="wcp-error">Error analizando: ${error}</span>`;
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

  predictionCard.className = "wcp-mini-card " + getProbLevelClass(short.pronostico_mas_probable.probabilidad);

  if (!short.recomendaciones.length) {
    recommendations.innerHTML = `<div class="wcp-recommendation">No hay apuestas con valor claro según el filtro actual.</div>`;
  } else {
    recommendations.innerHTML = short.recomendaciones.map(rec => `
      <article class="wcp-recommendation ${getProbLevelClass(rec.probabilidad_modelo)}">
        <span>Opción con valor</span>
        <strong>${rec.mercado}</strong>
        <div class="wcp-rec-tags">
          <span class="wcp-tag">Prob. <span class="wcp-probability-number">${rec.probabilidad_modelo}%</span></span>
          <span class="wcp-tag">Cuota ${rec.cuota}</span>
          <span class="wcp-tag">EV ${rec.valor_esperado}%</span>
          <span class="wcp-tag">${rec.fuerza}</span>
          <span class="wcp-tag">Confianza ${rec.confianza}</span>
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
    <div class="wcp-prob-row">
      <div class="wcp-prob-head">
        <span>${probLabels[key] || key}</span>
        <strong class="wcp-probability-number">${value.percentage}%</strong>
      </div>
      <div class="wcp-bar">
        <div class="wcp-bar-inner ${getBarClass(value.percentage)}" style="width:${Math.min(value.percentage, 100)}%"></div>
      </div>
    </div>
  `).join("");

  const expectedGoals = full.model.expected_goals;
  const teamAGoals = expectedGoals[teamA];
  const teamBGoals = expectedGoals[teamB];

  modelMetrics.innerHTML = `
    <article class="wcp-model-card">
      <span>Goles esperados ${teamA}</span>
      <strong>${teamAGoals}</strong>
      <small>Estimación del modelo Poisson</small>
    </article>
    <article class="wcp-model-card">
      <span>Goles esperados ${teamB}</span>
      <strong>${teamBGoals}</strong>
      <small>Estimación del modelo Poisson</small>
    </article>
    <article class="wcp-model-card">
      <span>Fuerza Elo ${teamA}</span>
      <strong>${full.teams.team_a.elo}</strong>
      <small>${full.teams.team_a.code}</small>
    </article>
    <article class="wcp-model-card">
      <span>Fuerza Elo ${teamB}</span>
      <strong>${full.teams.team_b.elo}</strong>
      <small>${full.teams.team_b.code}</small>
    </article>
  `;
}

function renderRanking() {
  let rows = [...currentRanking];

  const confidence = confidenceFilter.value;
  const market = marketFilter.value;

  if (confidence) {
    rows = rows.filter(item => item.confianza === confidence);
  }

  if (market) {
    rows = rows.filter(item => item.mercado.includes(market));
  }

  valueCount.textContent = currentRanking.length;
  bestEv.textContent = currentRanking.length ? `+${currentRanking[0].valor_esperado}%` : "—";

  if (!rows.length) {
    rankingList.innerHTML = `<div class="wcp-error">No hay oportunidades que coincidan con los filtros.</div>`;
    return;
  }

  rankingList.innerHTML = rows.map((item, index) => `
    <article class="wcp-ranking-item ${getProbLevelClass(item.probabilidad_modelo)}">
      <div class="wcp-rank-number">#${index + 1}</div>
      <div class="wcp-ranking-main">
        <strong>${flagHtml(item.team_a_code || "")} ${item.team_a} vs ${item.team_b} ${flagHtml(item.team_b_code || "")}</strong>
        <p>${item.mercado} · Prob. <span class="wcp-probability-number">${item.probabilidad_modelo}%</span> · Cuota ${item.cuota} · ${fmtDate(item.commence_time)}</p>
      </div>
      <div class="wcp-ranking-value">
        <div class="wcp-ev">+${item.valor_esperado}%</div>
        <span class="wcp-tag">${item.fuerza}</span>
      </div>
    </article>
  `).join("");
}

async function loadRanking(showLoading = true) {
  if (showLoading) {
    rankingList.innerHTML = `<div class="wcp-ranking-item">Calculando ranking...</div>`;
  }

  const response = await fetch("/api/value-ranking");
  const data = await response.json();

  currentRanking = data.ranking || [];
  renderRanking();
}

function saveHistory(data, match) {
  const history = JSON.parse(localStorage.getItem("predictionHistoryV16") || "[]");

  history.unshift({
    date: new Date().toISOString(),
    match: data.short.partido,
    code_a: match?.team_a_code || "",
    code_b: match?.team_b_code || "",
    resumen: data.short.resumen,
    recomendacion: data.short.recomendaciones[0]?.mercado || "Sin valor claro",
    ev: data.short.recomendaciones[0]?.valor_esperado || null
  });

  localStorage.setItem("predictionHistoryV16", JSON.stringify(history.slice(0, 20)));
  renderHistory();
}

function renderHistory() {
  const history = JSON.parse(localStorage.getItem("predictionHistoryV16") || "[]");

  if (!history.length) {
    historyList.innerHTML = `<div class="wcp-error">Todavía no has analizado partidos.</div>`;
    return;
  }

  historyList.innerHTML = history.map((item, index) => `
    <article class="wcp-ranking-item">
      <div class="wcp-rank-number">${index + 1}</div>
      <div class="wcp-ranking-main">
        <strong>${flagHtml(item.code_a)} ${item.match} ${flagHtml(item.code_b)}</strong>
        <p>${item.resumen}</p>
      </div>
      <div class="wcp-ranking-value">
        <div class="wcp-ev">${item.ev ? `+${item.ev}%` : "—"}</div>
        <span class="wcp-tag">${new Date(item.date).toLocaleString("es-ES")}</span>
      </div>
    </article>
  `).join("");
}



function propLevelClass(level) {
  if (level === "alta") return "wcp-level-high";
  if (level === "media") return "wcp-level-mid";
  return "wcp-level-low";
}

function renderSampleBlock(sample) {
  if (!sample) return "";

  const a = sample.team_a || {};
  const b = sample.team_b || {};

  function fixturesList(team) {
    const fixtures = team.fixtures_used || [];
    if (!fixtures.length) return "";

    return `
      <div class="wcp-history-used">
        <details>
          <summary>Ver partidos usados</summary>
          ${fixtures.map(fixture => `
            <p>${fixture.date ? new Date(fixture.date).toLocaleDateString("es-ES") : "Fecha desconocida"} · ${fixture.home || "Local"} vs ${fixture.away || "Visitante"}</p>
          `).join("")}
        </details>
      </div>
    `;
  }

  function avgLine(team) {
    const avg = team.averages || {};
    return `
      <p>Partidos históricos usados: <strong>${team.matches_used ?? "—"}</strong></p>
      <p>Partidos revisados: <strong>${team.fixtures_checked ?? "—"}</strong></p>
      <p>Córners a favor media: <strong>${avg.corners_for ?? avg.corners ?? "—"}</strong></p>
      <p>Córners permitidos media: <strong>${avg.corners_against ?? "—"}</strong></p>
      <p>Remates a favor media: <strong>${avg.shots_total_for ?? avg.shots_total ?? "—"}</strong></p>
      <p>Remates permitidos media: <strong>${avg.shots_total_against ?? "—"}</strong></p>
      <p>Remates puerta media: <strong>${avg.shots_on_goal_for ?? avg.shots_on_goal ?? "—"}</strong></p>
      <p>Saques puerta media: <strong>${avg.goal_kicks_for ?? avg.goal_kicks ?? "—"}</strong></p>
      ${fixturesList(team)}
    `;
  }

  return `
    <div class="wcp-sample-grid">
      <article class="wcp-sample-card">
        <h4>${a.name || "Equipo A"}</h4>
        ${avgLine(a)}
      </article>
      <article class="wcp-sample-card">
        <h4>${b.name || "Equipo B"}</h4>
        ${avgLine(b)}
      </article>
    </div>
  `;
}

function bestByCategory(markets) {
  const result = {};
  for (const item of markets || []) {
    if (!result[item.category] || item.probability > result[item.category].probability) {
      result[item.category] = item;
    }
  }
  return result;
}

function bestPlayersByMarket(playerMarkets) {
  const groups = {};
  for (const item of playerMarkets || []) {
    const key = item.market;
    if (!groups[key] || item.probability > groups[key].probability) {
      groups[key] = item;
    }
  }

  return Object.values(groups).sort((a, b) => b.probability - a.probability);
}

function renderBestOptionCard(item) {
  if (!item) return "";

  return `
    <article class="wcp-best-option-card ${propLevelClass(item.probability_level)}">
      <div class="wcp-best-option-head">
        <div>
          <div class="wcp-best-category">${item.category}</div>
          <h4>${item.market}</h4>
        </div>
        <div class="wcp-best-prob">${item.probability}%</div>
      </div>

      <div class="wcp-best-meta">
        <span class="wcp-tag">Media esperada ${item.lambda}</span>
        <span class="wcp-tag">Confianza ${item.confidence}</span>
        ${item.estimated ? `<span class="wcp-tag">Estimado</span>` : ""}
      </div>

      <p class="wcp-best-explanation">${item.explanation || ""}</p>
    </article>
  `;
}

function renderBestPlayerRow(item) {
  return `
    <article class="wcp-best-player-row ${propLevelClass(item.probability_level)}">
      <div>
        <strong>${item.player} · ${item.market}</strong>
        <span>${item.team_name} · ${item.position || "—"} · media ${item.avg_shots} · ${item.avg_minutes} min · muestra ${item.sample_size}</span>
      </div>
      <div class="wcp-best-player-prob">${item.probability}%</div>
    </article>
  `;
}

function renderPropMarkets(data) {
  if (!data.available) {
    propMarkets.innerHTML = `
      <div class="wcp-advanced-message">
        ${data.message || "No hay datos suficientes para calcular mercados especiales."}
        <br>
        <small>No se calculan porcentajes si no hay muestra histórica suficiente.</small>
      </div>
      ${renderSampleBlock(data.sample)}
    `;
    return;
  }

  const categoryOrder = [
    "Córners",
    "Remates",
    "Remates a puerta",
    "Saques de puerta",
    "Faltas"
  ];

  const grouped = bestByCategory(data.markets || []);
  const bestPlayers = bestPlayersByMarket(data.player_markets || []);

  const sourceBadge = data.source === "api_football_history"
    ? `<div class="wcp-source-badge wcp-source-api">Fuente: historial real API-Football</div>`
    : `<div class="wcp-source-badge wcp-source-local">Fuente: perfil local editable</div>`;

  propMarkets.innerHTML = `
    <div class="wcp-advanced-message">
      ${data.message || "Mejores opciones calculadas."}
      ${data.fallback_reason ? `<br><small>${data.fallback_reason}</small>` : ""}
      <br>
      <small>Se muestra únicamente la opción más probable por mercado.</small>
      ${sourceBadge}
    </div>

    ${renderSampleBlock(data.sample)}

    <h4>Mejor opción por mercado</h4>
    <div class="wcp-best-options-grid">
      ${categoryOrder.map(category => renderBestOptionCard(grouped[category])).join("")}
    </div>

    <section class="wcp-best-player-section">
      <h4>Mejores opciones de jugador</h4>
      <div class="wcp-best-player-list">
        ${bestPlayers.length ? bestPlayers.slice(0, 5).map(renderBestPlayerRow).join("") : `
          <div class="wcp-advanced-message">No hay datos de jugadores suficientes. Con perfil local solo se calculan mercados de equipo.</div>
        `}
      </div>
    </section>

    <br>

    <div class="wcp-advanced-message">
      <strong>Lectura rápida:</strong> si una tarjeta está en verde, el modelo la ve bastante probable; si está en amarillo, probabilidad media; si está en rojo, baja. No significa que sea apuesta segura.
    </div>
  `;
}


async function autoUpdateProfilesForCurrentMatch() {
  if (!currentAnalyzedMatch) return null;

  profileUpdateStatus.innerHTML = `
    <div class="wcp-update-message">
      Actualizando perfiles estadísticos desde API-Football...
    </div>
  `;

  try {
    const response = await fetch("/api/update-stat-profiles", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        team_names: [currentAnalyzedMatch.team_a, currentAnalyzedMatch.team_b],
        matches: 5
      })
    });

    if (!response.ok) {
      const error = await response.text();
      profileUpdateStatus.innerHTML = `
        <div class="wcp-update-message wcp-update-warn">
          No se pudieron actualizar perfiles automáticamente: ${error}
        </div>
      `;
      return null;
    }

    const data = await response.json();

    const updated = data.updated || [];
    const skipped = data.skipped || [];

    const statusClass = updated.length ? "wcp-update-ok" : "wcp-update-warn";

    profileUpdateStatus.innerHTML = `
      <div class="wcp-update-message ${statusClass}">
        ${data.message || "Actualización terminada."}
        ${
          updated.length
            ? `<br>Actualizados: ${updated.map(item => item.team).join(", ")}.`
            : `<br>No se actualizó ningún perfil con datos reales. Se usará caché local si existe.`
        }
        ${
          skipped.length
            ? `<br><small>Omitidos: ${skipped.map(item => `${item.team} (${item.reason})`).join("; ")}</small>`
            : ""
        }
      </div>
    `;

    return data;
  } catch (error) {
    profileUpdateStatus.innerHTML = `
      <div class="wcp-update-message wcp-update-warn">
        Error actualizando perfiles: ${error}
      </div>
    `;
    return null;
  }
}


async function loadPropMarkets() {
  if (!currentAnalyzedMatch) {
    propMarkets.innerHTML = `<div class="wcp-advanced-message">Primero analiza un partido.</div>`;
    return;
  }

  propMarkets.innerHTML = `<div class="wcp-advanced-message">Preparando cálculo de mejores opciones...</div>`;

  await autoUpdateProfilesForCurrentMatch();

  propMarkets.innerHTML = `<div class="wcp-advanced-message">Calculando mercados especiales...</div>`;

  const response = await fetch("/api/prop-markets", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({
      team_a: currentAnalyzedMatch.team_a,
      team_b: currentAnalyzedMatch.team_b,
      commence_time: currentAnalyzedMatch.commence_time
    })
  });

  if (!response.ok) {
    const error = await response.text();
    propMarkets.innerHTML = `<div class="wcp-error">Error calculando mercados especiales: ${error}</div>`;
    return;
  }

  const data = await response.json();
  renderPropMarkets(data);
}



function statValue(value) {
  if (value === null || value === undefined || value === "") return "—";
  return value;
}

function renderTeamStatsBlock(label, data) {
  if (!data) {
    return `
      <article class="wcp-stat-team-card">
        <h4>${label}</h4>
        <p class="wcp-panel-sub">Sin estadísticas disponibles.</p>
      </article>
    `;
  }

  const summary = data.summary || {};

  const rows = [
    ["Remates totales", summary.shots_total],
    ["Remates a puerta", summary.shots_on_goal],
    ["Córners", summary.corners],
    ["Posesión", summary.possession !== null && summary.possession !== undefined ? `${summary.possession}%` : null],
    ["Faltas", summary.fouls],
    ["Amarillas", summary.yellow_cards],
    ["Rojas", summary.red_cards],
    ["Pases", summary.passes],
    ["Pases precisos", summary.passes_accurate],
    ["xG", summary.expected_goals],
  ];

  return `
    <article class="wcp-stat-team-card">
      <h4>${data.team_name || label}</h4>
      <div class="wcp-stat-list">
        ${rows.map(([name, value]) => `
          <div class="wcp-stat-row">
            <span>${name}</span>
            <strong>${statValue(value)}</strong>
          </div>
        `).join("")}
      </div>
    </article>
  `;
}

function renderLineupBlock(label, lineup, playersData) {
  if (!lineup && !playersData) {
    return `
      <article class="wcp-lineup-card">
        <h4>${label}</h4>
        <p class="wcp-panel-sub">Sin alineación ni jugadores disponibles.</p>
      </article>
    `;
  }

  const startXI = lineup?.start_xi || [];
  const topPlayers = playersData?.top_players || [];

  return `
    <article class="wcp-lineup-card">
      <h4>${lineup?.team_name || playersData?.team_name || label}</h4>
      <div class="wcp-lineup-meta">
        Formación: ${lineup?.formation || "—"} · Entrenador: ${lineup?.coach || "—"}
      </div>

      <strong>Once inicial</strong>
      <div class="wcp-player-list">
        ${startXI.length ? startXI.slice(0, 11).map(player => `
          <div class="wcp-player-row">
            <span class="wcp-player-chip">${player.number || "—"}</span>
            <strong>${player.name || "Jugador"}</strong>
            <span>${player.position || ""}</span>
          </div>
        `).join("") : `<p class="wcp-panel-sub">No disponible.</p>`}
      </div>

      <br>
      <strong>Jugadores destacados</strong>
      <div class="wcp-player-list">
        ${topPlayers.length ? topPlayers.slice(0, 5).map(player => `
          <div class="wcp-player-row">
            <span class="wcp-player-chip">${player.rating ?? "—"}</span>
            <strong>${player.name || "Jugador"}</strong>
            <span>${player.position || ""}</span>
          </div>
        `).join("") : `<p class="wcp-panel-sub">No disponible.</p>`}
      </div>
    </article>
  `;
}

function renderAdvancedStats(data) {
  if (!data.available) {
    advancedStats.innerHTML = `
      <div class="wcp-advanced-message">
        ${data.message || "No hay estadísticas avanzadas disponibles para este partido."}
      </div>
    `;
    return;
  }

  const fixtureStatus = data.fixture?.status?.long || data.fixture?.status?.short || "Estado no disponible";

  advancedStats.innerHTML = `
    <div class="wcp-advanced-message">
      Partido encontrado en API-Football · Estado: <strong>${fixtureStatus}</strong>
    </div>

    <br>

    <div class="wcp-advanced-grid">
      ${renderTeamStatsBlock("Equipo A", data.team_statistics?.team_a)}
      ${renderTeamStatsBlock("Equipo B", data.team_statistics?.team_b)}
    </div>

    <div class="wcp-lineups">
      ${renderLineupBlock("Equipo A", data.lineups?.team_a, data.players?.team_a)}
      ${renderLineupBlock("Equipo B", data.lineups?.team_b, data.players?.team_b)}
    </div>
  `;
}

async function loadAdvancedStats() {
  if (!currentAnalyzedMatch) {
    advancedStats.innerHTML = `<div class="wcp-advanced-message">Primero analiza un partido.</div>`;
    return;
  }

  advancedStats.innerHTML = `<div class="wcp-advanced-message">Cargando estadísticas avanzadas...</div>`;

  const response = await fetch("/api/advanced-stats", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({
      team_a: currentAnalyzedMatch.team_a,
      team_b: currentAnalyzedMatch.team_b,
      commence_time: currentAnalyzedMatch.commence_time
    })
  });

  if (!response.ok) {
    const error = await response.text();
    advancedStats.innerHTML = `<div class="wcp-error">Error cargando estadísticas avanzadas: ${error}</div>`;
    return;
  }

  const data = await response.json();
  renderAdvancedStats(data);
}



document.querySelectorAll(".wcp-tab").forEach(button => {
  button.addEventListener("click", () => {
    document.querySelectorAll(".wcp-tab").forEach(tab => tab.classList.remove("wcp-tab-active"));
    document.querySelectorAll(".wcp-tab-panel").forEach(panel => panel.classList.remove("wcp-tab-panel-active"));

    button.classList.add("wcp-tab-active");

    const panelId = `${button.dataset.tab}Panel`;
    document.getElementById(panelId).classList.add("wcp-tab-panel-active");

    if (button.dataset.tab === "ranking") renderRanking();
    if (button.dataset.tab === "history") renderHistory();
  });
});

refreshBtn.addEventListener("click", () => {
  loadMatches();
});

rankingBtn.addEventListener("click", () => loadRanking(true));
advancedStatsBtn.addEventListener("click", loadAdvancedStats);
propMarketsBtn.addEventListener("click", loadPropMarkets);
searchInput.addEventListener("input", () => renderMatches(currentMatches));
groupFilter.addEventListener("change", () => renderMatches(currentMatches));
confidenceFilter.addEventListener("change", renderRanking);
marketFilter.addEventListener("change", renderRanking);

clearHistoryBtn.addEventListener("click", () => {
  localStorage.removeItem("predictionHistoryV16");
  renderHistory();
});

loadMatches();
renderHistory();
