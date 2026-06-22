from pydantic import BaseModel, Field


class OddsInput(BaseModel):
    team_a_win: float | None = Field(None, gt=1)
    draw: float | None = Field(None, gt=1)
    team_b_win: float | None = Field(None, gt=1)
    over_25: float | None = Field(None, gt=1)
    under_25: float | None = Field(None, gt=1)
    btts: float | None = Field(None, gt=1)


class AnalyzeMatchRequest(BaseModel):
    team_a: str
    team_b: str
    odds: OddsInput | None = None
    use_live_odds: bool = True
    avg_goals: float | None = Field(None, gt=0)
    max_goals: int = Field(12, ge=5, le=25)


class AdvancedStatsRequest(BaseModel):
    team_a: str
    team_b: str
    commence_time: str | None = None


class PropMarketsRequest(BaseModel):
    team_a: str
    team_b: str
    commence_time: str | None = None


class UpdateProfilesRequest(BaseModel):
    team_names: list[str]
    matches: int | None = None


class APIFootballDiagnosticsRequest(BaseModel):
    team_a: str
    team_b: str | None = None
    limit: int | None = 8


class FreeDataRefreshRequest(BaseModel):
    team_names: list[str] | None = None
    max_teams: int | None = 4
    matches: int | None = 5
