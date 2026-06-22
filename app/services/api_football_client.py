from __future__ import annotations

import math
import asyncio
from datetime import datetime, timedelta
from typing import Any
from pathlib import Path
import json
import hashlib

import httpx

from app.config import settings
from app.services.team_repository import normalize


FINISHED_STATUS = {"FT", "AET", "PEN"}


def load_local_stat_profiles() -> dict:
    path = Path("app/data/team_stat_profiles.json")
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def load_api_team_overrides() -> dict:
    path = Path("app/data/api_team_overrides.json")
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _cache_file_path() -> Path:
    path = Path("app/data/api_cache.json")
    if not path.exists():
        path.write_text("{}", encoding="utf-8")
    return path


def _read_api_cache() -> dict:
    path = _cache_file_path()
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_api_cache(cache: dict) -> None:
    path = _cache_file_path()
    path.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")


def _cache_key(path: str, params: dict[str, Any] | None) -> str:
    raw = json.dumps({"path": path, "params": params or {}}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _cache_is_fresh(saved_at: str | None) -> bool:
    if not saved_at:
        return False
    try:
        saved = datetime.fromisoformat(saved_at.replace("Z", "+00:00")).replace(tzinfo=None)
        return datetime.utcnow() - saved < timedelta(hours=int(settings.api_cache_ttl_hours))
    except Exception:
        return False


class APIFootballClient:
    BASE_URL = "https://v3.football.api-sports.io"

    def is_configured(self) -> bool:
        return bool(settings.api_football_key)

    def headers(self) -> dict[str, str]:
        return {"x-apisports-key": settings.api_football_key or ""}

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> dict:
        key = _cache_key(path, params)
        cache = _read_api_cache()
        cached = cache.get(key)

        if cached and _cache_is_fresh(cached.get("saved_at")):
            # No fiarse de búsquedas de equipo vacías: pueden venir de un 429 o una búsqueda mala.
            if not (path == "/teams" and not cached.get("payload", {}).get("response")):
                return cached["payload"]

        last_error = None

        for attempt in range(3):
            try:
                async with httpx.AsyncClient(timeout=40) as client:
                    response = await client.get(
                        f"{self.BASE_URL}{path}",
                        headers=self.headers(),
                        params=params or {},
                    )

                    if response.status_code == 429:
                        # If rate limited, prefer stale cache rather than failing.
                        if cached and cached.get("payload"):
                            return cached["payload"]

                        if attempt < 2:
                            await asyncio.sleep(2.0 + attempt)
                            continue

                    response.raise_for_status()
                    payload = response.json()

                    # No guardar /teams vacío para no bloquear futuras búsquedas correctas.
                    if not (path == "/teams" and not payload.get("response")):
                        cache[key] = {
                            "path": path,
                            "params": params or {},
                            "saved_at": datetime.utcnow().isoformat() + "Z",
                            "payload": payload,
                        }
                        _write_api_cache(cache)

                    return payload

            except Exception as exc:
                last_error = exc

                if cached and cached.get("payload"):
                    return cached["payload"]

                if attempt < 2 and "429" in str(exc):
                    await asyncio.sleep(2.0 + attempt)
                    continue

                raise

        raise last_error

    @staticmethod
    def _extract_date(commence_time: str | None) -> str | None:
        if not commence_time:
            return None
        try:
            value = commence_time.replace("Z", "+00:00")
            return datetime.fromisoformat(value).date().isoformat()
        except Exception:
            return commence_time[:10] if len(commence_time) >= 10 else None

    @staticmethod
    def _same_team(api_name: str, team: dict) -> bool:
        api = normalize(api_name)
        candidates = [team["name"], team.get("code", ""), *team.get("aliases", [])]
        normalized = [normalize(candidate) for candidate in candidates if candidate]
        return any(api == item or item in api or api in item for item in normalized)

    def _match_fixture(self, fixture: dict, team_a: dict, team_b: dict) -> bool:
        teams = fixture.get("teams", {})
        home = teams.get("home", {}).get("name", "")
        away = teams.get("away", {}).get("name", "")

        direct = self._same_team(home, team_a) and self._same_team(away, team_b)
        reverse = self._same_team(home, team_b) and self._same_team(away, team_a)

        return direct or reverse

    @staticmethod
    def _fixture_date_key(fixture: dict) -> str:
        return fixture.get("fixture", {}).get("date") or ""

    async def find_fixture(self, team_a: dict, team_b: dict, commence_time: str | None) -> dict | None:
        date = self._extract_date(commence_time)
        attempts = []

        if date:
            attempts.append({
                "date": date,
                "league": settings.api_football_league,
                "season": settings.api_football_season,
            })
            attempts.append({"date": date})

        attempts.append({
            "league": settings.api_football_league,
            "season": settings.api_football_season,
        })

        for params in attempts:
            try:
                payload = await self._get("/fixtures", params=params)
            except Exception:
                continue

            for fixture in payload.get("response", []):
                if self._match_fixture(fixture, team_a, team_b):
                    return fixture

        return None

    async def resolve_team_from_search(self, team: dict) -> dict | None:
        overrides = load_api_team_overrides()
        candidates = [team.get("name"), team.get("code"), *team.get("aliases", [])]
        normalized_candidates = [normalize(candidate) for candidate in candidates if candidate]

        # 1) Overrides fiables detectados por diagnóstico.
        for override_name, api_team in overrides.items():
            keys = [
                override_name,
                api_team.get("name"),
                api_team.get("code"),
                api_team.get("country"),
            ]

            if any(normalize(key) in normalized_candidates for key in keys if key):
                return {
                    "id": api_team.get("id"),
                    "name": api_team.get("name") or override_name,
                    "code": api_team.get("code"),
                    "country": api_team.get("country"),
                    "founded": api_team.get("founded"),
                    "national": api_team.get("national", True),
                    "logo": api_team.get("logo"),
                }

        searches = [team.get("name"), team.get("code"), *team.get("aliases", [])]

        # 2) Búsqueda normal.
        for query in searches:
            if not query:
                continue

            try:
                payload = await self._get("/teams", params={"search": query})
            except Exception:
                continue

            candidates_payload = payload.get("response", [])
            if not candidates_payload:
                continue

            scored = []

            for row in candidates_payload:
                api_team = row.get("team", {})
                name = api_team.get("name", "")
                score = 0

                if api_team.get("national"):
                    score += 100

                if self._same_team(name, team):
                    score += 80

                if normalize(name) == normalize(team.get("name", "")):
                    score += 50

                if normalize(api_team.get("code", "")) == normalize(team.get("code", "")):
                    score += 30

                scored.append((score, api_team))

            scored.sort(key=lambda item: item[0], reverse=True)

            if scored and scored[0][0] > 0:
                return scored[0][1]

        # 3) Fallback por país, porque algunos equipos nacionales no salen con search.
        country_queries = [
            team.get("name"),
            *team.get("aliases", []),
        ]

        for country in country_queries:
            if not country:
                continue

            try:
                payload = await self._get("/teams", params={"country": country})
            except Exception:
                continue

            rows = payload.get("response", [])
            national_rows = [row.get("team", {}) for row in rows if row.get("team", {}).get("national")]

            if national_rows:
                scored = []

                for api_team in national_rows:
                    name = api_team.get("name", "")
                    score = 100

                    if self._same_team(name, team):
                        score += 80

                    if normalize(api_team.get("code", "")) == normalize(team.get("code", "")):
                        score += 50

                    scored.append((score, api_team))

                scored.sort(key=lambda item: item[0], reverse=True)

                if scored:
                    return scored[0][1]

        return None

    async def fixture_statistics(self, fixture_id: int) -> list[dict]:
        payload = await self._get("/fixtures/statistics", params={"fixture": fixture_id})
        return payload.get("response", [])

    async def fixture_lineups(self, fixture_id: int) -> list[dict]:
        payload = await self._get("/fixtures/lineups", params={"fixture": fixture_id})
        return payload.get("response", [])

    async def fixture_players(self, fixture_id: int) -> list[dict]:
        payload = await self._get("/fixtures/players", params={"fixture": fixture_id})
        return payload.get("response", [])

    async def candidate_history_fixtures_for_team(self, team_id: int) -> list[dict]:
        pool = max(8, min(int(settings.api_football_history_pool), 35))
        candidates_by_id: dict[int, dict] = {}

        attempts = [
            {"team": team_id, "last": pool},
            {"team": team_id, "last": pool * 2},
        ]

        # Fallback por temporadas: útil si "last" devuelve partidos próximos o sin estadísticas.
        current_year = int(settings.api_football_season)
        for season in [current_year, current_year - 1, current_year - 2, current_year - 3, current_year - 4]:
            attempts.append({"team": team_id, "season": season})

        for params in attempts:
            try:
                payload = await self._get("/fixtures", params=params)
            except Exception:
                continue

            for fixture in payload.get("response", []):
                fixture_id = fixture.get("fixture", {}).get("id")
                status = fixture.get("fixture", {}).get("status", {}).get("short")
                if fixture_id and status in FINISHED_STATUS:
                    candidates_by_id[fixture_id] = fixture

        fixtures = list(candidates_by_id.values())
        fixtures.sort(key=self._fixture_date_key, reverse=True)
        return fixtures[: max(pool * 2, 20)]

    @staticmethod
    def _normalize_stat_value(value):
        if value is None:
            return None
        if isinstance(value, str):
            value = value.strip()
            if value.endswith("%"):
                try:
                    return float(value.replace("%", ""))
                except Exception:
                    return value
            try:
                return float(value)
            except Exception:
                return value
        return value

    @staticmethod
    def _num(value):
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            clean = value.replace("%", "").strip()
            try:
                return float(clean)
            except Exception:
                return None
        return None

    @staticmethod
    def _avg(values: list[float | int | None]) -> float | None:
        nums = [float(value) for value in values if value is not None]
        if not nums:
            return None
        return round(sum(nums) / len(nums), 3)

    @staticmethod
    def _mean_pair(a: float | None, b: float | None) -> float | None:
        values = [value for value in [a, b] if value is not None]
        if not values:
            return None
        return sum(values) / len(values)

    @staticmethod
    def _safe_lambda(value: float | None, fallback: float | None = None) -> float:
        if value is None:
            if fallback is None:
                return 0.0
            return max(float(fallback), 0.05)
        return max(float(value), 0.05)

    @staticmethod
    def poisson_over_probability(lmbda: float, line: float) -> float:
        if lmbda <= 0:
            return 0.0
        threshold = math.floor(line)
        cumulative = 0.0
        for k in range(threshold + 1):
            cumulative += math.exp(-lmbda) * (lmbda ** k) / math.factorial(k)
        return max(0.0, min(1.0, 1.0 - cumulative))

    @staticmethod
    def confidence_from_sample(sample_size: int, is_estimated: bool = False) -> str:
        if is_estimated:
            return "baja"
        if sample_size >= 5:
            return "alta"
        if sample_size >= 3:
            return "media"
        return "baja"

    @staticmethod
    def probability_strength(probability: float) -> str:
        if probability >= 70:
            return "alta"
        if probability >= 55:
            return "media"
        return "baja"

    @staticmethod
    def _statistics_map_for_team(raw_stats: list[dict], team_id: int | None = None, team_name: str | None = None) -> dict[str, Any] | None:
        for row in raw_stats:
            api_team = row.get("team", {})
            matches_id = team_id is not None and api_team.get("id") == team_id
            matches_name = team_name and normalize(api_team.get("name", "")) == normalize(team_name)

            if matches_id or matches_name:
                stats_map = {}
                for item in row.get("statistics", []):
                    stat_type = item.get("type")
                    if stat_type:
                        stats_map[stat_type] = APIFootballClient._normalize_stat_value(item.get("value"))
                return stats_map

        return None

    @staticmethod
    def _statistics_map_for_opponent(raw_stats: list[dict], team_id: int | None = None, team_name: str | None = None) -> dict[str, Any] | None:
        rows = raw_stats or []
        if len(rows) < 2:
            return None

        for row in rows:
            api_team = row.get("team", {})
            matches_id = team_id is not None and api_team.get("id") == team_id
            matches_name = team_name and normalize(api_team.get("name", "")) == normalize(team_name)

            if not (matches_id or matches_name):
                stats_map = {}
                for item in row.get("statistics", []):
                    stat_type = item.get("type")
                    if stat_type:
                        stats_map[stat_type] = APIFootballClient._normalize_stat_value(item.get("value"))
                return stats_map

        return None

    @staticmethod
    def _extract_stats_summary(stats_map: dict[str, Any] | None) -> dict[str, float | None]:
        stats_map = stats_map or {}
        off_goal = APIFootballClient._num(stats_map.get("Shots off Goal"))
        goal_kicks = APIFootballClient._num(stats_map.get("Goal Kicks"))
        goal_kicks_estimated = goal_kicks is None

        # Muchos partidos no traen Goal Kicks. Para no inventar "0", se estima con Shots off Goal,
        # pero marcado siempre como estimado y confianza baja.
        if goal_kicks is None:
            goal_kicks = off_goal

        return {
            "shots_total": APIFootballClient._num(stats_map.get("Total Shots")),
            "shots_on_goal": APIFootballClient._num(stats_map.get("Shots on Goal")),
            "shots_off_goal": off_goal,
            "blocked_shots": APIFootballClient._num(stats_map.get("Blocked Shots")),
            "corners": APIFootballClient._num(stats_map.get("Corner Kicks")),
            "possession": APIFootballClient._num(stats_map.get("Ball Possession")),
            "fouls": APIFootballClient._num(stats_map.get("Fouls")),
            "yellow_cards": APIFootballClient._num(stats_map.get("Yellow Cards")),
            "red_cards": APIFootballClient._num(stats_map.get("Red Cards")),
            "passes": APIFootballClient._num(stats_map.get("Total passes")),
            "passes_accurate": APIFootballClient._num(stats_map.get("Passes accurate")),
            "expected_goals": APIFootballClient._num(stats_map.get("expected_goals") or stats_map.get("Expected Goals")),
            "goal_kicks": goal_kicks,
            "goal_kicks_estimated": goal_kicks_estimated,
        }

    async def recent_team_profile(self, team_id: int, team_name: str, wanted: int) -> dict:
        fixtures = await self.candidate_history_fixtures_for_team(team_id)

        keys = [
            "corners_for", "corners_against",
            "shots_total_for", "shots_total_against",
            "shots_on_goal_for", "shots_on_goal_against",
            "shots_off_goal_for", "shots_off_goal_against",
            "goal_kicks_for", "goal_kicks_against",
            "fouls_for", "fouls_against",
            "yellow_cards_for", "yellow_cards_against",
            "passes_for", "possession",
        ]

        profile = {
            "team_id": team_id,
            "team_name": team_name,
            "sample_size": 0,
            "values": {key: [] for key in keys},
            "averages": {},
            "goal_kicks_estimated": True,
            "fixtures_used": [],
            "fixtures_checked": 0,
        }

        for fixture in fixtures:
            if profile["sample_size"] >= wanted:
                break

            fixture_id = fixture.get("fixture", {}).get("id")
            if not fixture_id:
                continue

            profile["fixtures_checked"] += 1

            try:
                raw_stats = await self.fixture_statistics(fixture_id)
            except Exception:
                continue

            own_map = self._statistics_map_for_team(raw_stats, team_id=team_id, team_name=team_name)
            opp_map = self._statistics_map_for_opponent(raw_stats, team_id=team_id, team_name=team_name)

            if not own_map:
                continue

            own = self._extract_stats_summary(own_map)
            opp = self._extract_stats_summary(opp_map)

            # Necesitamos al menos una estadística real de las que usamos para que el partido cuente.
            has_real_signal = any(
                own.get(key) is not None
                for key in ["corners", "shots_total", "shots_on_goal", "fouls"]
            )

            if not has_real_signal:
                continue

            profile["values"]["corners_for"].append(own.get("corners"))
            profile["values"]["corners_against"].append(opp.get("corners"))
            profile["values"]["shots_total_for"].append(own.get("shots_total"))
            profile["values"]["shots_total_against"].append(opp.get("shots_total"))
            profile["values"]["shots_on_goal_for"].append(own.get("shots_on_goal"))
            profile["values"]["shots_on_goal_against"].append(opp.get("shots_on_goal"))
            profile["values"]["shots_off_goal_for"].append(own.get("shots_off_goal"))
            profile["values"]["shots_off_goal_against"].append(opp.get("shots_off_goal"))
            profile["values"]["goal_kicks_for"].append(own.get("goal_kicks"))
            profile["values"]["goal_kicks_against"].append(opp.get("goal_kicks"))
            profile["values"]["fouls_for"].append(own.get("fouls"))
            profile["values"]["fouls_against"].append(opp.get("fouls"))
            profile["values"]["yellow_cards_for"].append(own.get("yellow_cards"))
            profile["values"]["yellow_cards_against"].append(opp.get("yellow_cards"))
            profile["values"]["passes_for"].append(own.get("passes"))
            profile["values"]["possession"].append(own.get("possession"))

            if own.get("goal_kicks_estimated") is False:
                profile["goal_kicks_estimated"] = False

            profile["sample_size"] += 1
            profile["fixtures_used"].append({
                "id": fixture_id,
                "date": fixture.get("fixture", {}).get("date"),
                "home": fixture.get("teams", {}).get("home", {}).get("name"),
                "away": fixture.get("teams", {}).get("away", {}).get("name"),
            })

        for key, values in profile["values"].items():
            profile["averages"][key] = self._avg(values)

        # Alias para que el front antiguo siga pintando.
        profile["averages"]["corners"] = profile["averages"].get("corners_for")
        profile["averages"]["shots_total"] = profile["averages"].get("shots_total_for")
        profile["averages"]["shots_on_goal"] = profile["averages"].get("shots_on_goal_for")
        profile["averages"]["goal_kicks"] = profile["averages"].get("goal_kicks_for")
        profile["averages"]["fouls"] = profile["averages"].get("fouls_for")

        return profile

    async def recent_player_profile(self, team_id: int, team_name: str, wanted: int) -> dict:
        fixtures = await self.candidate_history_fixtures_for_team(team_id)
        players: dict[str, dict] = {}
        fixtures_with_players = 0

        for fixture in fixtures:
            if fixtures_with_players >= wanted:
                break

            fixture_id = fixture.get("fixture", {}).get("id")
            if not fixture_id:
                continue

            try:
                raw_players = await self.fixture_players(fixture_id)
            except Exception:
                continue

            found_team_players = False

            for team_row in raw_players:
                api_team = team_row.get("team", {})
                if api_team.get("id") != team_id and normalize(api_team.get("name", "")) != normalize(team_name):
                    continue

                for player_row in team_row.get("players", []):
                    player = player_row.get("player", {})
                    stats_list = player_row.get("statistics", [])
                    if not player.get("name") or not stats_list:
                        continue

                    stats = stats_list[0]
                    games = stats.get("games", {})
                    shots = stats.get("shots", {})
                    goals = stats.get("goals", {})
                    passes = stats.get("passes", {})

                    name = player.get("name")
                    item = players.setdefault(name, {
                        "name": name,
                        "team_name": team_name,
                        "appearances": 0,
                        "minutes": [],
                        "positions": [],
                        "shots_total": [],
                        "shots_on": [],
                        "goals": [],
                        "assists": [],
                        "key_passes": [],
                    })

                    minutes = self._num(games.get("minutes")) or 0
                    if minutes <= 0:
                        continue

                    found_team_players = True
                    item["appearances"] += 1
                    item["minutes"].append(minutes)
                    if games.get("position"):
                        item["positions"].append(games.get("position"))
                    item["shots_total"].append(self._num(shots.get("total")) or 0)
                    item["shots_on"].append(self._num(shots.get("on")) or 0)
                    item["goals"].append(self._num(goals.get("total")) or 0)
                    item["assists"].append(self._num(goals.get("assists")) or 0)
                    item["key_passes"].append(self._num(passes.get("key")) or 0)

            if found_team_players:
                fixtures_with_players += 1

        parsed = []

        for item in players.values():
            appearances = item["appearances"]
            if appearances == 0:
                continue

            avg_minutes = self._avg(item["minutes"]) or 0
            avg_shots = self._avg(item["shots_total"]) or 0
            avg_shots_on = self._avg(item["shots_on"]) or 0
            avg_key_passes = self._avg(item["key_passes"]) or 0

            minutes_factor = min(avg_minutes / 75, 1.0)
            lambda_shots = max(avg_shots * minutes_factor, 0.01)
            lambda_sot = max(avg_shots_on * minutes_factor, 0.01)

            positions = [pos for pos in item["positions"] if pos]
            position = max(set(positions), key=positions.count) if positions else "—"

            parsed.append({
                "name": item["name"],
                "team_name": team_name,
                "position": position,
                "appearances": appearances,
                "avg_minutes": round(avg_minutes, 1),
                "avg_shots": round(avg_shots, 2),
                "avg_shots_on": round(avg_shots_on, 2),
                "avg_key_passes": round(avg_key_passes, 2),
                "prob_over_0_5_shots": round(self.poisson_over_probability(lambda_shots, 0.5) * 100, 1),
                "prob_over_1_5_shots": round(self.poisson_over_probability(lambda_shots, 1.5) * 100, 1),
                "prob_over_0_5_shots_on": round(self.poisson_over_probability(lambda_sot, 0.5) * 100, 1),
                "confidence": self.confidence_from_sample(appearances, is_estimated=avg_minutes < 45),
            })

        parsed = sorted(
            parsed,
            key=lambda player: (
                player["prob_over_0_5_shots"],
                player["avg_shots"],
                player["avg_minutes"],
            ),
            reverse=True,
        )

        return {
            "team_id": team_id,
            "team_name": team_name,
            "fixtures_with_players": fixtures_with_players,
            "players": parsed[:12],
        }

    def parse_team_statistics(self, raw_stats: list[dict], team_a: dict, team_b: dict) -> dict:
        result = {}

        for row in raw_stats:
            team_name = row.get("team", {}).get("name", "Equipo")
            side = "team_a" if self._same_team(team_name, team_a) else "team_b" if self._same_team(team_name, team_b) else normalize(team_name)

            stats_map = {}
            for item in row.get("statistics", []):
                stat_type = item.get("type")
                value = self._normalize_stat_value(item.get("value"))
                if stat_type:
                    stats_map[stat_type] = value

            summary = self._extract_stats_summary(stats_map)

            result[side] = {
                "team_name": team_name,
                "statistics": stats_map,
                "summary": summary,
            }

        return result

    def parse_lineups(self, raw_lineups: list[dict], team_a: dict, team_b: dict) -> dict:
        result = {}

        for row in raw_lineups:
            team_name = row.get("team", {}).get("name", "Equipo")
            side = "team_a" if self._same_team(team_name, team_a) else "team_b" if self._same_team(team_name, team_b) else normalize(team_name)

            start_xi = []
            for item in row.get("startXI", []):
                player = item.get("player", {})
                start_xi.append({
                    "name": player.get("name"),
                    "number": player.get("number"),
                    "position": player.get("pos"),
                    "grid": player.get("grid"),
                })

            substitutes = []
            for item in row.get("substitutes", [])[:8]:
                player = item.get("player", {})
                substitutes.append({
                    "name": player.get("name"),
                    "number": player.get("number"),
                    "position": player.get("pos"),
                })

            result[side] = {
                "team_name": team_name,
                "formation": row.get("formation"),
                "coach": row.get("coach", {}).get("name"),
                "start_xi": start_xi,
                "substitutes": substitutes,
            }

        return result

    def parse_players(self, raw_players: list[dict], team_a: dict, team_b: dict) -> dict:
        result = {}

        for team_row in raw_players:
            team_name = team_row.get("team", {}).get("name", "Equipo")
            side = "team_a" if self._same_team(team_name, team_a) else "team_b" if self._same_team(team_name, team_b) else normalize(team_name)

            parsed_players = []

            for player_row in team_row.get("players", []):
                player = player_row.get("player", {})
                stats_list = player_row.get("statistics", [])

                if not stats_list:
                    continue

                stats = stats_list[0]
                games = stats.get("games", {})
                shots = stats.get("shots", {})
                goals = stats.get("goals", {})
                passes = stats.get("passes", {})
                tackles = stats.get("tackles", {})
                duels = stats.get("duels", {})
                cards = stats.get("cards", {})

                rating_raw = games.get("rating")
                try:
                    rating = float(rating_raw) if rating_raw is not None else None
                except Exception:
                    rating = None

                parsed_players.append({
                    "name": player.get("name"),
                    "position": games.get("position"),
                    "rating": rating,
                    "minutes": games.get("minutes"),
                    "shots_total": shots.get("total"),
                    "shots_on": shots.get("on"),
                    "goals": goals.get("total"),
                    "assists": goals.get("assists"),
                    "passes": passes.get("total"),
                    "key_passes": passes.get("key"),
                    "tackles": tackles.get("total"),
                    "duels_won": duels.get("won"),
                    "yellow": cards.get("yellow"),
                    "red": cards.get("red"),
                })

            parsed_players = sorted(
                parsed_players,
                key=lambda item: item["rating"] if item["rating"] is not None else -1,
                reverse=True,
            )

            result[side] = {
                "team_name": team_name,
                "top_players": parsed_players[:8],
            }

        return result

    async def advanced_match_data(self, team_a: dict, team_b: dict, commence_time: str | None) -> dict:
        if not self.is_configured():
            return {"configured": False, "available": False, "message": "Falta API_FOOTBALL_KEY en el .env."}

        fixture = await self.find_fixture(team_a, team_b, commence_time)

        if not fixture:
            return {
                "configured": True,
                "available": False,
                "message": "No he encontrado este partido en API-Football. Puede que el nombre, fecha, liga o temporada no coincidan.",
            }

        fixture_id = fixture.get("fixture", {}).get("id")

        if not fixture_id:
            return {"configured": True, "available": False, "message": "API-Football encontró el partido, pero no devolvió fixture_id."}

        raw_stats, raw_lineups, raw_players, errors = [], [], [], []

        try:
            raw_stats = await self.fixture_statistics(fixture_id)
        except Exception as exc:
            errors.append(f"statistics: {exc}")

        try:
            raw_lineups = await self.fixture_lineups(fixture_id)
        except Exception as exc:
            errors.append(f"lineups: {exc}")

        try:
            raw_players = await self.fixture_players(fixture_id)
        except Exception as exc:
            errors.append(f"players: {exc}")

        return {
            "configured": True,
            "available": bool(raw_stats or raw_lineups or raw_players),
            "message": "Datos avanzados cargados." if (raw_stats or raw_lineups or raw_players) else "El partido existe, pero todavía no hay estadísticas/alineaciones disponibles.",
            "fixture": {
                "id": fixture_id,
                "date": fixture.get("fixture", {}).get("date"),
                "status": fixture.get("fixture", {}).get("status", {}),
                "league": fixture.get("league", {}),
                "teams": fixture.get("teams", {}),
                "goals": fixture.get("goals", {}),
                "score": fixture.get("score", {}),
            },
            "team_statistics": self.parse_team_statistics(raw_stats, team_a, team_b),
            "lineups": self.parse_lineups(raw_lineups, team_a, team_b),
            "players": self.parse_players(raw_players, team_a, team_b),
            "errors": errors,
        }

    def _make_market(self, category: str, market: str, lmbda: float, line: float, sample_size: int, estimated: bool = False, explanation: str = "") -> dict:
        probability = round(self.poisson_over_probability(lmbda, line) * 100, 1)
        return {
            "category": category,
            "market": market,
            "line": line,
            "lambda": round(lmbda, 2),
            "probability": probability,
            "probability_level": self.probability_strength(probability),
            "confidence": self.confidence_from_sample(sample_size, is_estimated=estimated),
            "estimated": estimated,
            "explanation": explanation,
        }

    async def _resolve_match_team_ids(self, team_a: dict, team_b: dict, commence_time: str | None) -> tuple[dict | None, dict | None, dict | None]:
        fixture = await self.find_fixture(team_a, team_b, commence_time)

        if fixture:
            teams = fixture.get("teams", {})
            home = teams.get("home", {})
            away = teams.get("away", {})

            if self._same_team(home.get("name", ""), team_a):
                return fixture, home, away
            return fixture, away, home

        api_a = await self.resolve_team_from_search(team_a)
        api_b = await self.resolve_team_from_search(team_b)
        return None, api_a, api_b


    @staticmethod
    def _local_profile_to_sample(team_name: str, profile: dict) -> dict:
        averages = {
            "corners_for": profile.get("corners_for"),
            "corners_against": profile.get("corners_against"),
            "shots_total_for": profile.get("shots_total_for"),
            "shots_total_against": profile.get("shots_total_against"),
            "shots_on_goal_for": profile.get("shots_on_goal_for"),
            "shots_on_goal_against": profile.get("shots_on_goal_against"),
            "goal_kicks_for": profile.get("goal_kicks_for"),
            "goal_kicks_against": profile.get("goal_kicks_against"),
            "fouls_for": profile.get("fouls_for"),
            "fouls_against": profile.get("fouls_against"),
            "corners": profile.get("corners_for"),
            "shots_total": profile.get("shots_total_for"),
            "shots_on_goal": profile.get("shots_on_goal_for"),
            "goal_kicks": profile.get("goal_kicks_for"),
            "fouls": profile.get("fouls_for"),
        }
        return {
            "name": team_name,
            "id": None,
            "matches_used": "perfil local",
            "fixtures_checked": "perfil local",
            "fixtures_used": [],
            "averages": averages,
            "notes": profile.get("notes", "Perfil estadístico local editable."),
        }

    @staticmethod
    def _profile_for_team(team: dict, profiles: dict) -> tuple:
        candidates = [team.get("name"), team.get("code"), *team.get("aliases", [])]
        candidates = [candidate for candidate in candidates if candidate]

        for name, profile in profiles.items():
            if normalize(name) in [normalize(candidate) for candidate in candidates]:
                return name, profile

        for name, profile in profiles.items():
            n = normalize(name)
            if any(n in normalize(candidate) or normalize(candidate) in n for candidate in candidates):
                return name, profile

        return None, None

    def _build_prop_markets_from_profiles(self, team_a: dict, team_b: dict, reason: str) -> dict:
        profiles = load_local_stat_profiles()
        name_a, profile_a = self._profile_for_team(team_a, profiles)
        name_b, profile_b = self._profile_for_team(team_b, profiles)

        if not profile_a or not profile_b:
            return {
                "configured": True,
                "available": False,
                "source": "none",
                "message": "No hay historial API ni perfil local suficiente para estos equipos.",
                "markets": [],
                "player_markets": [],
            }

        def expected_total(metric_for: str, metric_against: str) -> float:
            team_a_expected = self._mean_pair(profile_a.get(metric_for), profile_b.get(metric_against))
            team_b_expected = self._mean_pair(profile_b.get(metric_for), profile_a.get(metric_against))
            return self._safe_lambda(team_a_expected) + self._safe_lambda(team_b_expected)

        total_corners_lambda = expected_total("corners_for", "corners_against")
        total_shots_lambda = expected_total("shots_total_for", "shots_total_against")
        total_sot_lambda = expected_total("shots_on_goal_for", "shots_on_goal_against")
        total_goal_kicks_lambda = expected_total("goal_kicks_for", "goal_kicks_against")
        total_fouls_lambda = expected_total("fouls_for", "fouls_against")
        sample_size = 3

        markets = [
            self._make_market("Córners", "Más de 6.5 córners", total_corners_lambda, 6.5, sample_size, estimated=True, explanation="Perfil local editable: córners a favor/permitidos + Poisson."),
            self._make_market("Córners", "Más de 7.5 córners", total_corners_lambda, 7.5, sample_size, estimated=True, explanation="Perfil local editable: córners a favor/permitidos + Poisson."),
            self._make_market("Córners", "Más de 8.5 córners", total_corners_lambda, 8.5, sample_size, estimated=True, explanation="Perfil local editable: córners a favor/permitidos + Poisson."),
            self._make_market("Remates", "Más de 18.5 remates totales", total_shots_lambda, 18.5, sample_size, estimated=True, explanation="Perfil local editable: remates a favor/permitidos + Poisson."),
            self._make_market("Remates", "Más de 21.5 remates totales", total_shots_lambda, 21.5, sample_size, estimated=True, explanation="Perfil local editable: remates a favor/permitidos + Poisson."),
            self._make_market("Remates a puerta", "Más de 6.5 remates a puerta", total_sot_lambda, 6.5, sample_size, estimated=True, explanation="Perfil local editable: remates a puerta a favor/permitidos + Poisson."),
            self._make_market("Remates a puerta", "Más de 7.5 remates a puerta", total_sot_lambda, 7.5, sample_size, estimated=True, explanation="Perfil local editable: remates a puerta a favor/permitidos + Poisson."),
            self._make_market("Saques de puerta", "Más de 13.5 saques de puerta", total_goal_kicks_lambda, 13.5, sample_size, estimated=True, explanation="Perfil local editable: saques de puerta estimados + Poisson."),
            self._make_market("Saques de puerta", "Más de 15.5 saques de puerta", total_goal_kicks_lambda, 15.5, sample_size, estimated=True, explanation="Perfil local editable: saques de puerta estimados + Poisson."),
            self._make_market("Faltas", "Más de 22.5 faltas", total_fouls_lambda, 22.5, sample_size, estimated=True, explanation="Perfil local editable: faltas a favor/permitidas + Poisson."),
        ]

        markets = sorted(markets, key=lambda item: item["probability"], reverse=True)

        return {
            "configured": True,
            "available": True,
            "source": "local_profile",
            "message": "API-Football no devolvió historial suficiente. Se han usado perfiles estadísticos locales editables.",
            "fallback_reason": reason,
            "sample": {
                "recent_matches_requested": "perfil local",
                "team_a": self._local_profile_to_sample(name_a or team_a["name"], profile_a),
                "team_b": self._local_profile_to_sample(name_b or team_b["name"], profile_b),
            },
            "markets": markets,
            "player_markets": [],
            "notes": [
                "Fuente: perfil local editable en app/data/team_stat_profiles.json.",
                "No es historial API real; sirve como fallback para que la app pueda estimar mercados.",
                "Puedes mejorar la precisión editando las medias de cada selección en ese JSON.",
            ],
        }



    @staticmethod
    def _read_profiles_file() -> dict:
        path = Path("app/data/team_stat_profiles.json")
        if not path.exists():
            return {}
        return json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def _write_profiles_file(profiles: dict) -> None:
        path = Path("app/data/team_stat_profiles.json")
        path.write_text(json.dumps(profiles, ensure_ascii=False, indent=2), encoding="utf-8")

    def _profile_from_api_history(self, profile: dict) -> dict:
        avg = profile.get("averages", {})
        return {
            "corners_for": avg.get("corners_for"),
            "corners_against": avg.get("corners_against"),
            "shots_total_for": avg.get("shots_total_for"),
            "shots_total_against": avg.get("shots_total_against"),
            "shots_on_goal_for": avg.get("shots_on_goal_for"),
            "shots_on_goal_against": avg.get("shots_on_goal_against"),
            "fouls_for": avg.get("fouls_for"),
            "fouls_against": avg.get("fouls_against"),
            "goal_kicks_for": avg.get("goal_kicks_for"),
            "goal_kicks_against": avg.get("goal_kicks_against"),
            "source": "api_football_auto_update",
            "matches_used": profile.get("sample_size"),
            "fixtures_checked": profile.get("fixtures_checked"),
            "fixtures_used": profile.get("fixtures_used", []),
            "updated_at": datetime.utcnow().isoformat() + "Z",
            "notes": "Perfil actualizado automáticamente desde API-Football.",
        }

    @staticmethod
    def _clean_profile(profile: dict) -> dict:
        # Evita guardar None encima de datos locales útiles.
        return {key: value for key, value in profile.items() if value is not None}

    async def update_local_profiles_from_api(self, teams: list[dict], wanted: int | None = None) -> dict:
        if not self.is_configured():
            return {
                "configured": False,
                "updated": [],
                "skipped": [],
                "message": "Falta API_FOOTBALL_KEY en el .env.",
            }

        wanted_matches = wanted or int(settings.api_football_recent_matches)
        wanted_matches = max(2, min(wanted_matches, 8))

        profiles = self._read_profiles_file()
        updated = []
        skipped = []

        for team in teams:
            api_team = await self.resolve_team_from_search(team)

            if not api_team or not api_team.get("id"):
                skipped.append({
                    "team": team.get("name"),
                    "reason": "No se encontró el equipo en API-Football.",
                })
                continue

            profile = await self.recent_team_profile(
                team_id=api_team["id"],
                team_name=api_team.get("name") or team["name"],
                wanted=wanted_matches,
            )

            if profile.get("sample_size", 0) < 2:
                skipped.append({
                    "team": team.get("name"),
                    "api_team": api_team.get("name"),
                    "reason": "API-Football no devolvió muestra suficiente con estadísticas reales.",
                    "matches_used": profile.get("sample_size", 0),
                    "fixtures_checked": profile.get("fixtures_checked", 0),
                })
                continue

            new_profile = self._clean_profile(self._profile_from_api_history(profile))

            # Guardamos con el nombre interno del proyecto, así el fallback lo encuentra siempre.
            profiles[team["name"]] = {
                **profiles.get(team["name"], {}),
                **new_profile,
            }

            updated.append({
                "team": team["name"],
                "api_team": api_team.get("name"),
                "matches_used": profile.get("sample_size"),
                "fixtures_checked": profile.get("fixtures_checked"),
                "updated_profile": profiles[team["name"]],
            })

        self._write_profiles_file(profiles)

        return {
            "configured": True,
            "updated": updated,
            "skipped": skipped,
            "message": f"Perfiles actualizados: {len(updated)}. Omitidos: {len(skipped)}.",
        }


    def _local_runtime_profile(self, project_team: dict, source_reason: str) -> tuple[dict | None, dict | None]:
        profiles = load_local_stat_profiles()
        name, profile = self._profile_for_team(project_team, profiles)

        if not profile:
            return None, None

        averages = {
            "corners_for": profile.get("corners_for"),
            "corners_against": profile.get("corners_against"),
            "shots_total_for": profile.get("shots_total_for"),
            "shots_total_against": profile.get("shots_total_against"),
            "shots_on_goal_for": profile.get("shots_on_goal_for"),
            "shots_on_goal_against": profile.get("shots_on_goal_against"),
            "goal_kicks_for": profile.get("goal_kicks_for"),
            "goal_kicks_against": profile.get("goal_kicks_against"),
            "fouls_for": profile.get("fouls_for"),
            "fouls_against": profile.get("fouls_against"),
            "corners": profile.get("corners_for"),
            "shots_total": profile.get("shots_total_for"),
            "shots_on_goal": profile.get("shots_on_goal_for"),
            "goal_kicks": profile.get("goal_kicks_for"),
            "fouls": profile.get("fouls_for"),
        }

        runtime_profile = {
            "team_id": None,
            "team_name": name or project_team["name"],
            "sample_size": 3,
            "fixtures_checked": "perfil local",
            "fixtures_used": [],
            "averages": averages,
            "goal_kicks_estimated": True,
            "profile_source": "local_profile",
            "profile_reason": source_reason,
        }

        sample = self._local_profile_to_sample(name or project_team["name"], profile)
        return runtime_profile, sample

    async def _api_or_local_runtime_profile(self, project_team: dict, api_team: dict | None, wanted: int) -> tuple[dict | None, dict | None, str]:
        if api_team and api_team.get("id"):
            try:
                api_profile = await self.recent_team_profile(
                    team_id=api_team["id"],
                    team_name=api_team.get("name") or project_team["name"],
                    wanted=wanted,
                )

                if api_profile.get("sample_size", 0) >= 2:
                    api_profile["profile_source"] = "api_football_history"
                    api_profile["profile_reason"] = "Historial real API-Football."
                    sample = {
                        "name": api_team.get("name") or project_team["name"],
                        "id": api_team.get("id"),
                        "matches_used": api_profile["sample_size"],
                        "fixtures_checked": api_profile["fixtures_checked"],
                        "fixtures_used": api_profile["fixtures_used"],
                        "averages": api_profile["averages"],
                    }
                    return api_profile, sample, "api_football_history"
            except Exception as exc:
                local_profile, local_sample = self._local_runtime_profile(
                    project_team,
                    source_reason=f"API-Football falló para este equipo: {exc}",
                )
                return local_profile, local_sample, "local_profile"

            local_profile, local_sample = self._local_runtime_profile(
                project_team,
                source_reason=f"API-Football encontró el equipo, pero no devolvió muestra estadística suficiente.",
            )
            return local_profile, local_sample, "local_profile"

        local_profile, local_sample = self._local_runtime_profile(
            project_team,
            source_reason="No se encontró ID del equipo en API-Football.",
        )
        return local_profile, local_sample, "local_profile"


    def cache_info(self) -> dict:
        cache = _read_api_cache()
        entries = list(cache.values())

        fresh = 0
        stale = 0

        for entry in entries:
            if _cache_is_fresh(entry.get("saved_at")):
                fresh += 1
            else:
                stale += 1

        return {
            "entries": len(entries),
            "fresh": fresh,
            "stale": stale,
            "ttl_hours": int(settings.api_cache_ttl_hours),
        }

    def clear_cache(self) -> dict:
        _write_api_cache({})
        return {"cleared": True, "entries": 0}


    async def prop_market_predictions(self, team_a: dict, team_b: dict, commence_time: str | None) -> dict:
        if not self.is_configured():
            return {"configured": False, "available": False, "message": "Falta API_FOOTBALL_KEY en el .env."}

        wanted = max(2, min(int(settings.api_football_recent_matches), 5))

        fixture, team_a_api, team_b_api = await self._resolve_match_team_ids(team_a, team_b, commence_time)

        team_a_profile, team_a_sample, team_a_source = await self._api_or_local_runtime_profile(team_a, team_a_api, wanted)
        team_b_profile, team_b_sample, team_b_source = await self._api_or_local_runtime_profile(team_b, team_b_api, wanted)

        if not team_a_profile or not team_b_profile:
            return {
                "configured": True,
                "available": False,
                "source": "none",
                "message": "No hay datos suficientes ni en API-Football ni en el perfil local.",
                "markets": [],
                "player_markets": [],
            }

        avg_a = team_a_profile["averages"]
        avg_b = team_b_profile["averages"]

        def expected_total(metric_for: str, metric_against: str) -> float:
            team_a_expected = self._mean_pair(avg_a.get(metric_for), avg_b.get(metric_against))
            team_b_expected = self._mean_pair(avg_b.get(metric_for), avg_a.get(metric_against))
            return self._safe_lambda(team_a_expected) + self._safe_lambda(team_b_expected)

        numeric_samples = [
            value for value in [team_a_profile.get("sample_size"), team_b_profile.get("sample_size")]
            if isinstance(value, int)
        ]
        min_sample = min(numeric_samples) if numeric_samples else 3

        any_local = team_a_source != "api_football_history" or team_b_source != "api_football_history"
        source = "api_football_history" if not any_local else "mixed_api_local" if (team_a_source == "api_football_history" or team_b_source == "api_football_history") else "local_profile"

        total_corners_lambda = expected_total("corners_for", "corners_against")
        total_shots_lambda = expected_total("shots_total_for", "shots_total_against")
        total_sot_lambda = expected_total("shots_on_goal_for", "shots_on_goal_against")
        total_goal_kicks_lambda = expected_total("goal_kicks_for", "goal_kicks_against")
        total_fouls_lambda = expected_total("fouls_for", "fouls_against")

        goal_kicks_estimated = bool(
            team_a_profile.get("goal_kicks_estimated") or team_b_profile.get("goal_kicks_estimated") or any_local
        )

        estimated = any_local

        markets = [
            self._make_market("Córners", "Más de 6.5 córners", total_corners_lambda, 6.5, min_sample, estimated=estimated, explanation="Córners a favor/permitidos + Poisson."),
            self._make_market("Córners", "Más de 7.5 córners", total_corners_lambda, 7.5, min_sample, estimated=estimated, explanation="Córners a favor/permitidos + Poisson."),
            self._make_market("Córners", "Más de 8.5 córners", total_corners_lambda, 8.5, min_sample, estimated=estimated, explanation="Córners a favor/permitidos + Poisson."),
            self._make_market("Remates", "Más de 18.5 remates totales", total_shots_lambda, 18.5, min_sample, estimated=estimated, explanation="Remates a favor/permitidos + Poisson."),
            self._make_market("Remates", "Más de 21.5 remates totales", total_shots_lambda, 21.5, min_sample, estimated=estimated, explanation="Remates a favor/permitidos + Poisson."),
            self._make_market("Remates a puerta", "Más de 6.5 remates a puerta", total_sot_lambda, 6.5, min_sample, estimated=estimated, explanation="Remates a puerta a favor/permitidos + Poisson."),
            self._make_market("Remates a puerta", "Más de 7.5 remates a puerta", total_sot_lambda, 7.5, min_sample, estimated=estimated, explanation="Remates a puerta a favor/permitidos + Poisson."),
            self._make_market("Saques de puerta", "Más de 13.5 saques de puerta", total_goal_kicks_lambda, 13.5, min_sample, estimated=goal_kicks_estimated, explanation="Saques de puerta; si no existe el dato, se aproxima con perfil local/tiros fuera."),
            self._make_market("Saques de puerta", "Más de 15.5 saques de puerta", total_goal_kicks_lambda, 15.5, min_sample, estimated=goal_kicks_estimated, explanation="Saques de puerta; si no existe el dato, se aproxima con perfil local/tiros fuera."),
            self._make_market("Faltas", "Más de 22.5 faltas", total_fouls_lambda, 22.5, min_sample, estimated=estimated, explanation="Faltas a favor/permitidas + Poisson."),
        ]

        markets = sorted(markets, key=lambda item: item["probability"], reverse=True)

        source_message = {
            "api_football_history": "Mercados generados con historial real de API-Football para ambos equipos.",
            "mixed_api_local": "Mercados generados combinando API-Football para el equipo disponible y perfil local para el otro.",
            "local_profile": "Mercados generados con perfiles locales porque API-Football no devolvió historial suficiente.",
        }[source]

        return {
            "configured": True,
            "available": True,
            "source": source,
            "message": source_message,
            "fallback_reason": "; ".join(
                reason for reason in [
                    team_a_profile.get("profile_reason") if team_a_source != "api_football_history" else None,
                    team_b_profile.get("profile_reason") if team_b_source != "api_football_history" else None,
                ] if reason
            ),
            "fixture": {
                "id": fixture.get("fixture", {}).get("id") if fixture else None,
                "date": fixture.get("fixture", {}).get("date") if fixture else None,
                "status": fixture.get("fixture", {}).get("status", {}) if fixture else {},
                "teams": fixture.get("teams", {}) if fixture else {},
            },
            "sample": {
                "recent_matches_requested": wanted,
                "team_a": team_a_sample,
                "team_b": team_b_sample,
            },
            "markets": markets,
            "player_markets": [],
            "notes": [
                "La app evita duplicar llamadas a API-Football para no quemar el plan Free.",
                "Si un equipo no existe en API-Football, se usa perfil local solo para ese equipo.",
                "Los mercados de jugador quedan desactivados cuando no hay ambos equipos con historial API suficiente.",
            ],
        }
