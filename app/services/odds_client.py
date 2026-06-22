from __future__ import annotations

import json
from pathlib import Path
import httpx

from app.config import settings
from app.models import OddsInput
from app.services.team_repository import TeamRepository, normalize


FIXTURES_PATH = Path(__file__).resolve().parents[1] / "data" / "fixtures.json"


class OddsClient:
    BASE_URL = "https://api.the-odds-api.com/v4"

    def __init__(self, repository: TeamRepository):
        self.api_key = settings.the_odds_api_key
        self.repository = repository

    def is_configured(self) -> bool:
        return bool(self.api_key)

    async def fetch_odds_events(self) -> list[dict]:
        if not self.api_key:
            return []
        params = {
            "apiKey": self.api_key,
            "regions": settings.the_odds_regions,
            "markets": settings.the_odds_markets,
            "oddsFormat": settings.the_odds_odds_format,
        }
        if settings.the_odds_bookmaker:
            params["bookmakers"] = settings.the_odds_bookmaker

        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(f"{self.BASE_URL}/sports/{settings.the_odds_sport_key}/odds", params=params)
            response.raise_for_status()
            return response.json()

    async def list_matches(self) -> dict:
        if not self.is_configured():
            return {"source": "fallback", "matches": self._fallback_matches()}

        try:
            events = await self.fetch_odds_events()
            matches = []
            for event in events:
                parsed = self._parse_event(event)
                if parsed:
                    matches.append(parsed)

            if matches:
                return {"source": "the_odds_api", "matches": matches}

            return {"source": "fallback_empty_api", "matches": self._fallback_matches()}
        except Exception as exc:
            return {"source": "fallback_error", "error": str(exc), "matches": self._fallback_matches()}

    def _fallback_matches(self) -> list[dict]:
        with FIXTURES_PATH.open("r", encoding="utf-8") as file:
            fixtures = json.load(file)

        matches = []
        for fixture in fixtures:
            try:
                team_a = self.repository.resolve(fixture["team_a"])
                team_b = self.repository.resolve(fixture["team_b"])
            except Exception:
                continue

            matches.append({
                "id": fixture["id"],
                "team_a": team_a["name"],
                "team_b": team_b["name"],
                "team_a_code": team_a["code"],
                "team_b_code": team_b["code"],
                "team_a_flag": team_a.get("flag", ""),
                "team_b_flag": team_b.get("flag", ""),
                "commence_time": fixture["commence_time"],
                "odds": fixture.get("odds"),
                "source": "fallback"
            })

        return matches

    def _parse_event(self, event: dict) -> dict | None:
        home_name = event.get("home_team")
        away_name = event.get("away_team")
        if not home_name or not away_name:
            return None

        try:
            team_a = self.repository.resolve(home_name)
            team_b = self.repository.resolve(away_name)
        except Exception:
            return None

        odds = self._extract_best_odds(event, team_a, team_b)

        return {
            "id": event.get("id"),
            "team_a": team_a["name"],
            "team_b": team_b["name"],
            "team_a_code": team_a["code"],
            "team_b_code": team_b["code"],
            "team_a_flag": team_a.get("flag", ""),
            "team_b_flag": team_b.get("flag", ""),
            "commence_time": event.get("commence_time"),
            "odds": odds.model_dump() if odds else None,
            "source": "the_odds_api"
        }

    @staticmethod
    def _same_team(api_team: str, known_team: dict) -> bool:
        api = normalize(api_team)
        candidates = [known_team["name"], known_team["code"], *known_team.get("aliases", [])]
        return any(api == normalize(candidate) for candidate in candidates)

    def _extract_best_odds(self, event: dict, team_a: dict, team_b: dict) -> OddsInput | None:
        best = {"team_a_win": None, "draw": None, "team_b_win": None, "over_25": None, "under_25": None, "btts": None}

        for bookmaker in event.get("bookmakers", []):
            for market in bookmaker.get("markets", []):
                key = market.get("key")

                if key == "h2h":
                    for outcome in market.get("outcomes", []):
                        name = outcome.get("name", "")
                        price = outcome.get("price")
                        if price is None:
                            continue
                        if self._same_team(name, team_a):
                            best["team_a_win"] = max(best["team_a_win"] or 0, price)
                        elif self._same_team(name, team_b):
                            best["team_b_win"] = max(best["team_b_win"] or 0, price)
                        elif normalize(name) in {"draw", "empate", "tie"}:
                            best["draw"] = max(best["draw"] or 0, price)

                if key == "totals":
                    for outcome in market.get("outcomes", []):
                        name = normalize(outcome.get("name", ""))
                        price = outcome.get("price")
                        point = outcome.get("point")
                        if price is None or point != 2.5:
                            continue
                        if name == "over":
                            best["over_25"] = max(best["over_25"] or 0, price)
                        elif name == "under":
                            best["under_25"] = max(best["under_25"] or 0, price)

        if not any(value for value in best.values()):
            return None
        return OddsInput(**best)

    async def find_match_odds(self, team_a: dict, team_b: dict) -> OddsInput | None:
        if not self.is_configured():
            return None
        events = await self.fetch_odds_events()
        for event in events:
            parsed = self._parse_event(event)
            if not parsed:
                continue
            direct = parsed["team_a"] == team_a["name"] and parsed["team_b"] == team_b["name"]
            reverse = parsed["team_a"] == team_b["name"] and parsed["team_b"] == team_a["name"]
            if direct or reverse:
                return self._extract_best_odds(event, team_a, team_b)
        return None
