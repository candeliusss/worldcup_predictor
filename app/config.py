from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    the_odds_api_key: str | None = None
    the_odds_sport_key: str = "soccer_fifa_world_cup"
    the_odds_regions: str = "eu"
    the_odds_markets: str = "h2h,totals"
    the_odds_odds_format: str = "decimal"
    the_odds_bookmaker: str | None = None

    api_football_key: str | None = None
    api_football_host: str = "v3.football.api-sports.io"
    api_football_league: int = 1
    api_football_season: int = 2026
    api_football_recent_matches: int = 5
    api_football_history_pool: int = 18
    api_cache_ttl_hours: int = 24

    model_avg_goals: float = 2.45
    model_min_expected_goals: float = 0.55
    min_value_ev_percentage: float = 5

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()
