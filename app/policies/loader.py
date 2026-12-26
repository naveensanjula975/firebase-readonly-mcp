import json
from pathlib import Path
from typing import Any

from app.policies.collection_policy import CollectionPolicy
from app.policies.field_policy import public_name


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate collection policy key")
    return result


def load_policies(path: Path) -> dict[str, CollectionPolicy]:
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique)
    if not isinstance(data, dict) or not 1 <= len(data) <= 100 or not all(map(public_name, data)):
        raise ValueError("Invalid collection policy")
    return {key: CollectionPolicy.model_validate(value) for key, value in data.items()}
