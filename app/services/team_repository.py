import json
import unicodedata
from pathlib import Path
from fastapi import HTTPException

DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "teams.json"


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.strip().lower())
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = value.replace(".", "").replace("-", " ")
    return " ".join(value.split())


class TeamRepository:
    def __init__(self, data_path: Path = DATA_PATH):
        self.data_path = data_path

    def load(self) -> dict:
        with self.data_path.open("r", encoding="utf-8") as file:
            return json.load(file)

    def all(self) -> list[dict]:
        return sorted(self.load().values(), key=lambda item: (item["group"], item["name"]))

    def alias_index(self) -> dict[str, dict]:
        index = {}
        for team in self.load().values():
            candidates = [team["name"], team["code"], *team.get("aliases", [])]
            for candidate in candidates:
                index[normalize(candidate)] = team
        return index

    def resolve(self, name: str) -> dict:
        index = self.alias_index()
        key = normalize(name)
        if key in index:
            return index[key]

        import difflib
        close = difflib.get_close_matches(key, index.keys(), n=1, cutoff=0.78)
        if close:
            return index[close[0]]

        raise HTTPException(status_code=404, detail=f"No encuentro el equipo '{name}'.")
