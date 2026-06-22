import math


def poisson_pmf(k: int, lam: float) -> float:
    return math.exp(-lam) * (lam ** k) / math.factorial(k)


def elo_expected_score(elo_a: float, elo_b: float) -> float:
    return 1 / (1 + 10 ** (-(elo_a - elo_b) / 400))


def fair_odd(probability: float) -> float:
    return float("inf") if probability <= 0 else 1 / probability


def expected_value(probability: float, odd: float) -> float:
    return probability * (odd - 1) - (1 - probability)


def score_grid(lambda_a: float, lambda_b: float, max_goals: int) -> dict[tuple[int, int], float]:
    probs_a = [poisson_pmf(i, lambda_a) for i in range(max_goals + 1)]
    probs_b = [poisson_pmf(j, lambda_b) for j in range(max_goals + 1)]
    grid = {(a, b): pa * pb for a, pa in enumerate(probs_a) for b, pb in enumerate(probs_b)}
    total = sum(grid.values())
    return {score: prob / total for score, prob in grid.items()}


def expected_score_from_lambdas(lambda_a: float, lambda_b: float, max_goals: int) -> float:
    grid = score_grid(lambda_a, lambda_b, max_goals)
    p_win = sum(p for (a, b), p in grid.items() if a > b)
    p_draw = sum(p for (a, b), p in grid.items() if a == b)
    return p_win + 0.5 * p_draw


def solve_lambdas_from_elo(elo_a: float, elo_b: float, avg_goals: float, min_expected_goals: float, max_goals: int) -> tuple[float, float]:
    target = elo_expected_score(elo_a, elo_b)
    low = min_expected_goals
    high = max(avg_goals - min_expected_goals, min_expected_goals)

    for _ in range(60):
        mid = (low + high) / 2
        lambda_a = mid
        lambda_b = max(avg_goals - mid, min_expected_goals)
        estimate = expected_score_from_lambdas(lambda_a, lambda_b, max_goals)
        if estimate < target:
            low = mid
        else:
            high = mid

    lambda_a = (low + high) / 2
    lambda_b = max(avg_goals - lambda_a, min_expected_goals)
    return lambda_a, lambda_b


def summarize_probabilities(grid: dict[tuple[int, int], float]) -> dict:
    return {
        "team_a_win": sum(p for (a, b), p in grid.items() if a > b),
        "draw": sum(p for (a, b), p in grid.items() if a == b),
        "team_b_win": sum(p for (a, b), p in grid.items() if a < b),
        "over_25": sum(p for (a, b), p in grid.items() if a + b > 2),
        "under_25": sum(p for (a, b), p in grid.items() if a + b <= 2),
        "btts": sum(p for (a, b), p in grid.items() if a > 0 and b > 0),
    }


def analyze_market(probability: float, odd: float | None) -> dict | None:
    if odd is None:
        return None
    ev = expected_value(probability, odd)
    return {
        "bookmaker_odd": odd,
        "implied_probability_percentage": round((1 / odd) * 100, 2),
        "model_probability_percentage": round(probability * 100, 2),
        "fair_odd": round(fair_odd(probability), 3),
        "expected_value": round(ev, 5),
        "expected_value_percentage": round(ev * 100, 2),
        "has_value": ev > 0,
    }


def predict_match(team_a: dict, team_b: dict, odds=None, avg_goals: float = 2.45, min_expected_goals: float = 0.55, max_goals: int = 12) -> dict:
    lambda_a, lambda_b = solve_lambdas_from_elo(team_a["elo"], team_b["elo"], avg_goals, min_expected_goals, max_goals)
    grid = score_grid(lambda_a, lambda_b, max_goals)
    raw_probs = summarize_probabilities(grid)

    probabilities = {
        market: {"raw": value, "percentage": round(value * 100, 2), "fair_odd": round(fair_odd(value), 3)}
        for market, value in raw_probs.items()
    }

    most_likely_scores = [
        {"score": f"{a}-{b}", "probability": round(prob, 5), "percentage": round(prob * 100, 2)}
        for (a, b), prob in sorted(grid.items(), key=lambda item: item[1], reverse=True)[:8]
    ]

    odds_analysis = {}
    if odds:
        markets = {
            "team_a_win": odds.team_a_win,
            "draw": odds.draw,
            "team_b_win": odds.team_b_win,
            "over_25": odds.over_25,
            "under_25": odds.under_25,
            "btts": odds.btts,
        }
        odds_analysis = {market: analyze_market(raw_probs[market], odd) for market, odd in markets.items()}

    return {
        "match": f"{team_a['name']} vs {team_b['name']}",
        "teams": {"team_a": team_a, "team_b": team_b},
        "model": {
            "type": "Elo + Poisson",
            "avg_goals": avg_goals,
            "min_expected_goals": min_expected_goals,
            "expected_goals": {team_a["name"]: round(lambda_a, 3), team_b["name"]: round(lambda_b, 3)},
            "elo_expected_score_team_a": round(elo_expected_score(team_a["elo"], team_b["elo"]), 4),
        },
        "probabilities": probabilities,
        "most_likely_scores": most_likely_scores,
        "odds_analysis": odds_analysis,
    }
