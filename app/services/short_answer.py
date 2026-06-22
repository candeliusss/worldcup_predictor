from app.config import settings


def market_label(market: str, team_a: str, team_b: str) -> str:
    return {
        "team_a_win": f"{team_a} gana",
        "draw": "Empate",
        "team_b_win": f"{team_b} gana",
        "over_25": "Over 2.5 goles",
        "under_25": "Under 2.5 goles",
        "btts": "Ambos marcan",
    }.get(market, market)


def value_strength(ev_percentage: float) -> str:
    if ev_percentage >= 8:
        return "valor fuerte"
    if ev_percentage >= 4:
        return "valor interesante"
    if ev_percentage > 0:
        return "valor débil"
    return "sin valor"


def confidence_level(probability_percentage: float) -> str:
    if probability_percentage >= 70:
        return "alta"
    if probability_percentage >= 55:
        return "media"
    return "baja"


def build_short_answer(result: dict) -> dict:
    team_a = result["teams"]["team_a"]["name"]
    team_b = result["teams"]["team_b"]["name"]
    probabilities = result["probabilities"]
    odds_analysis = result.get("odds_analysis", {})

    most_probable_market = max(
        ["team_a_win", "draw", "team_b_win", "over_25", "under_25"],
        key=lambda market: probabilities[market]["percentage"]
    )

    recommendations = []
    for market, analysis in odds_analysis.items():
        if analysis is None:
            continue

        ev = analysis["expected_value_percentage"]
        probability = analysis["model_probability_percentage"]

        if ev >= settings.min_value_ev_percentage:
            recommendations.append({
                "market_key": market,
                "mercado": market_label(market, team_a, team_b),
                "probabilidad_modelo": probability,
                "cuota": analysis["bookmaker_odd"],
                "valor_esperado": ev,
                "fuerza": value_strength(ev),
                "confianza": confidence_level(probability),
            })

    recommendations = sorted(recommendations, key=lambda item: item["valor_esperado"], reverse=True)
    best_prediction = market_label(most_probable_market, team_a, team_b)

    if recommendations:
        best_value = recommendations[0]
        resumen = (
            f"Lo más probable según el modelo es {best_prediction}. "
            f"La mejor opción con valor es {best_value['mercado']} "
            f"con {best_value['probabilidad_modelo']}% de probabilidad, cuota {best_value['cuota']} "
            f"y EV {best_value['valor_esperado']}%."
        )
    else:
        resumen = f"Lo más probable según el modelo es {best_prediction}, pero no hay valor claro con las cuotas actuales."

    return {
        "partido": result["match"],
        "resumen": resumen,
        "pronostico_mas_probable": {
            "mercado": best_prediction,
            "probabilidad": probabilities[most_probable_market]["percentage"],
            "cuota_justa": probabilities[most_probable_market]["fair_odd"],
        },
        "recomendaciones": recommendations[:3],
        "marcador_mas_probable": result["most_likely_scores"][0],
        "aviso": "Modelo estadístico básico. No garantiza aciertos ni beneficios.",
    }
