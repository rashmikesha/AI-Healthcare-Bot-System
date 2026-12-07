"""Loads the JSON seed files (used by the Django seed command and the offline evaluation script)."""
import json
import pathlib

DATA = pathlib.Path(__file__).resolve().parent.parent / "data"


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def load_all_mappings():
    """Singlish/synonym mappings plus the native-script mappings shipped inside language packs."""
    maps = list(load("keyword_mappings.json"))
    for f in sorted(DATA.glob("lang_*.json")):
        for m in json.loads(f.read_text(encoding="utf-8")).get("mappings", []):
            maps.append({"term": m["term"], "english": m["english"], "kind": "native"})
    return maps
