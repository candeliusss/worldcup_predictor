from fastapi import FastAPI
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.models import AnalyzeMatchRequest, AdvancedStatsRequest, PropMarketsRequest, UpdateProfilesRequest, FreeDataRefreshRequest, APIFootballDiagnosticsRequest, OddsInput
from app.services.team_repository import TeamRepository
from app.services.odds_client import OddsClient
from app.services.predictor import predict_match
from app.services.short_answer import build_short_answer
from app.services.api_football_client import APIFootballClient

app = FastAPI(
    title="Mundial Betting WebApp v3",
    description="App web para analizar partidos con Elo + Poisson + cuotas.",
    version="3.0.0",
)

repository = TeamRepository()
odds_client = OddsClient(repository)
api_football_client = APIFootballClient()

app.mount("/static", StaticFiles(directory="app/static"), name="static")


@app.get("/")
def root():
    return RedirectResponse("/app-v23")


@app.get("/app")
def web_app_old_alias():
    return FileResponse("app/static/index.html")


@app.get("/app-v5")
def web_app():
    return FileResponse("app/static/index.html")


@app.get("/api/status")
def status():
    return {
        "status": "ok",
        "has_odds_api_key": odds_client.is_configured(),
        "model_avg_goals": settings.model_avg_goals,
        "model_min_expected_goals": settings.model_min_expected_goals,
        "min_value_ev_percentage": settings.min_value_ev_percentage,
        "has_api_football_key": api_football_client.is_configured(),
    }


@app.get("/api/teams")
def teams():
    return repository.all()


@app.get("/api/matches")
async def matches():
    return await odds_client.list_matches()


async def analyze_internal(team_a_name: str, team_b_name: str, odds_data=None, use_live_odds=True):
    team_a = repository.resolve(team_a_name)
    team_b = repository.resolve(team_b_name)

    odds = OddsInput(**odds_data) if isinstance(odds_data, dict) else odds_data

    if use_live_odds and odds_client.is_configured():
        live_odds = await odds_client.find_match_odds(team_a, team_b)
        if live_odds:
            odds = live_odds

    full = predict_match(
        team_a=team_a,
        team_b=team_b,
        odds=odds,
        avg_goals=settings.model_avg_goals,
        min_expected_goals=settings.model_min_expected_goals,
        max_goals=12,
    )

    short = build_short_answer(full)

    return {
        "short": short,
        "full": full,
        "used_odds": odds.model_dump() if odds else None,
    }


@app.post("/api/analyze-match")
async def analyze_match(request: AnalyzeMatchRequest):
    return await analyze_internal(
        team_a_name=request.team_a,
        team_b_name=request.team_b,
        odds_data=request.odds,
        use_live_odds=request.use_live_odds,
    )


@app.get("/api/value-ranking")
async def value_ranking():
    matches_payload = await odds_client.list_matches()
    rows = []

    for match in matches_payload.get("matches", []):
        analysis = await analyze_internal(
            team_a_name=match["team_a"],
            team_b_name=match["team_b"],
            odds_data=match.get("odds"),
            use_live_odds=False,
        )

        for rec in analysis["short"].get("recomendaciones", []):
            rows.append({
                "match_id": match["id"],
                "team_a": match["team_a"],
                "team_b": match["team_b"],
                "team_a_flag": match.get("team_a_flag", ""),
                "team_b_flag": match.get("team_b_flag", ""),
                "commence_time": match.get("commence_time"),
                "mercado": rec["mercado"],
                "probabilidad_modelo": rec["probabilidad_modelo"],
                "cuota": rec["cuota"],
                "valor_esperado": rec["valor_esperado"],
                "fuerza": rec["fuerza"],
                "confianza": rec["confianza"],
                "resumen": analysis["short"]["resumen"],
                "source": match.get("source"),
            })

    rows = sorted(rows, key=lambda item: item["valor_esperado"], reverse=True)

    return {
        "source": matches_payload.get("source"),
        "min_value_ev_percentage": settings.min_value_ev_percentage,
        "ranking": rows[:20],
    }


@app.get("/app-v6")
def web_app_v6():
    return FileResponse("app/static/index.html")


@app.get("/app-v7")
def web_app_v7():
    return FileResponse("app/static/index_v7.html")


@app.get("/app-v8")
def web_app_v8():
    return FileResponse("app/static/index_v8.html")


@app.get("/app-v9")
def web_app_v9():
    return FileResponse("app/static/index_v9.html")


@app.get("/app-v10")
def web_app_v10():
    return FileResponse("app/static/index_v10.html")


@app.get("/app-v11")
def web_app_v11():
    return FileResponse("app/static/index_v11.html")


@app.post("/api/advanced-stats")
async def advanced_stats(request: AdvancedStatsRequest):
    team_a = repository.resolve(request.team_a)
    team_b = repository.resolve(request.team_b)

    return await api_football_client.advanced_match_data(
        team_a=team_a,
        team_b=team_b,
        commence_time=request.commence_time,
    )


@app.get("/app-v12")
def web_app_v12():
    return FileResponse("app/static/index_v12.html")


@app.post("/api/prop-markets")
async def prop_markets(request: PropMarketsRequest):
    team_a = repository.resolve(request.team_a)
    team_b = repository.resolve(request.team_b)

    return await api_football_client.prop_market_predictions(
        team_a=team_a,
        team_b=team_b,
        commence_time=request.commence_time,
    )


@app.get("/app-v13")
def web_app_v13():
    return FileResponse("app/static/index_v13.html")


@app.get("/app-v14")
def web_app_v14():
    return FileResponse("app/static/index_v14.html")


@app.get("/app-v15")
def web_app_v15():
    return FileResponse("app/static/index_v15.html")


@app.get("/app-v16")
def web_app_v16():
    return FileResponse("app/static/index_v16.html")


@app.post("/api/update-stat-profiles")
async def update_stat_profiles(request: UpdateProfilesRequest):
    teams = [repository.resolve(name) for name in request.team_names]

    return await api_football_client.update_local_profiles_from_api(
        teams=teams,
        wanted=request.matches,
    )


@app.get("/app-v17")
def web_app_v17():
    return FileResponse("app/static/index_v17.html")


@app.get("/app-v18")
def web_app_v18():
    return FileResponse("app/static/index_v18.html")


@app.post("/api/api-football-diagnostics")
async def api_football_diagnostics(request: APIFootballDiagnosticsRequest):
    result = {
        "configured": api_football_client.is_configured(),
        "team_a_input": request.team_a,
        "team_b_input": request.team_b,
        "status": None,
        "teams": {},
        "fixtures": {},
        "statistics_probe": {},
        "errors": [],
        "interpretation": [],
    }

    if not api_football_client.is_configured():
        result["interpretation"].append("No hay API_FOOTBALL_KEY configurada en el .env.")
        return result

    try:
        result["status"] = await api_football_client._get("/status")
    except Exception as exc:
        result["errors"].append(f"/status: {exc}")
        result["interpretation"].append("La API key o la conexión fallan incluso en /status.")
        return result

    team_inputs = [request.team_a]
    if request.team_b:
        team_inputs.append(request.team_b)

    for name in team_inputs:
        try:
            team = repository.resolve(name)
            api_team = await api_football_client.resolve_team_from_search(team)
            result["teams"][name] = {
                "resolved_project_team": team,
                "api_team": api_team,
            }

            if not api_team or not api_team.get("id"):
                result["interpretation"].append(f"No he podido encontrar ID de API-Football para {name}.")
                continue

            fixtures = await api_football_client.candidate_history_fixtures_for_team(api_team["id"])
            limit = max(1, min(request.limit or 8, 12))
            result["fixtures"][name] = [
                {
                    "id": f.get("fixture", {}).get("id"),
                    "date": f.get("fixture", {}).get("date"),
                    "status": f.get("fixture", {}).get("status", {}),
                    "home": f.get("teams", {}).get("home", {}).get("name"),
                    "away": f.get("teams", {}).get("away", {}).get("name"),
                    "league": f.get("league", {}).get("name"),
                    "season": f.get("league", {}).get("season"),
                }
                for f in fixtures[:limit]
            ]

            stats_probe = []
            for fixture in fixtures[:limit]:
                fixture_id = fixture.get("fixture", {}).get("id")
                if not fixture_id:
                    continue
                try:
                    stats = await api_football_client.fixture_statistics(fixture_id)
                    stats_probe.append({
                        "fixture_id": fixture_id,
                        "date": fixture.get("fixture", {}).get("date"),
                        "match": f"{fixture.get('teams', {}).get('home', {}).get('name')} vs {fixture.get('teams', {}).get('away', {}).get('name')}",
                        "statistics_response_count": len(stats),
                        "teams_returned": [row.get("team", {}).get("name") for row in stats],
                        "stat_types": [
                            item.get("type")
                            for row in stats
                            for item in row.get("statistics", [])
                        ][:40],
                    })
                except Exception as exc:
                    stats_probe.append({
                        "fixture_id": fixture_id,
                        "error": str(exc),
                    })

            result["statistics_probe"][name] = stats_probe

            usable = [
                row for row in stats_probe
                if row.get("statistics_response_count", 0) >= 2 and row.get("stat_types")
            ]

            if not fixtures:
                result["interpretation"].append(f"API-Football encuentra el equipo {name}, pero no devuelve partidos terminados históricos.")
            elif not usable:
                result["interpretation"].append(f"API-Football devuelve partidos para {name}, pero no estadísticas completas en los últimos fixtures revisados.")
            else:
                result["interpretation"].append(f"API-Football sí devuelve estadísticas para {name}: {len(usable)} fixtures con datos.")

        except Exception as exc:
            result["errors"].append(f"{name}: {exc}")

    return result


@app.get("/app-v19")
def web_app_v19():
    return FileResponse("app/static/index_v19.html")


@app.get("/app-v20")
def web_app_v20():
    return FileResponse("app/static/index_v20.html")


@app.get("/api/cache-info")
async def cache_info():
    return api_football_client.cache_info()


@app.post("/api/clear-api-cache")
async def clear_api_cache():
    return api_football_client.clear_cache()


@app.post("/api/refresh-free-data")
async def refresh_free_data(request: FreeDataRefreshRequest):
    team_names = request.team_names or []

    if not team_names:
        matches_payload = await matches()
        seen = []
        for item in matches_payload.get("matches", []):
            for name in [item.get("team_a"), item.get("team_b")]:
                if name and name not in seen:
                    seen.append(name)
            if len(seen) >= (request.max_teams or 4):
                break
        team_names = seen

    max_teams = max(1, min(request.max_teams or 4, 8))
    team_names = team_names[:max_teams]

    teams = [repository.resolve(name) for name in team_names]

    updated = await api_football_client.update_local_profiles_from_api(
        teams=teams,
        wanted=request.matches,
    )

    return {
        "requested_teams": team_names,
        "update_result": updated,
        "cache": api_football_client.cache_info(),
    }


@app.get("/app-v21")
def web_app_v21():
    return FileResponse("app/static/index_v21.html")


@app.get("/app-v22")
def web_app_v22():
    return FileResponse("app/static/index_v22.html")


@app.get("/app-v23")
def web_app_v23():
    return FileResponse("app/static/index_v23.html")


@app.get("/manifest.webmanifest")
def manifest():
    return FileResponse("app/static/manifest.webmanifest", media_type="application/manifest+json")


@app.get("/sw.js")
def service_worker():
    return FileResponse("app/static/sw.js", media_type="application/javascript")
