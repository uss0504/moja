import bisect
import secrets
from itertools import accumulate
from pathlib import Path
from typing import Any, List, Optional, Sequence

import yaml


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
CONFIG_PATH = BASE_DIR / "config.yaml"
HISTORY_PATH = DATA_DIR / "boss_history.yaml"


def boss_identifier(item: dict, source: Optional[str] = None) -> str:
    item_id = item.get("id")
    if item_id is not None:
        if source is not None:
            return f"id:{source}:{item_id}"
        return f"id:{item_id}"

    page_id = item.get("pageid")
    if page_id is not None:
        return f"pageid:{page_id}"

    title = item.get("title")
    if title:
        return f"title:{title}"

    raise ValueError(f"보스 식별자가 없습니다: {item!r}")


def adjusted_weights(
    population: Sequence[dict],
    history: Sequence[str],
    recent_multipliers: Sequence[float],
    identifiers: Optional[Sequence[str]] = None,
) -> List[float]:
    if identifiers is not None and len(identifiers) != len(population):
        raise ValueError("population과 identifiers의 길이가 같아야 합니다.")

    recent_positions = {}
    for position, identifier in enumerate(history):
        recent_positions.setdefault(identifier, position)

    weights = []
    for index, item in enumerate(population):
        weight = item.get("weight", 1)
        identifier = identifiers[index] if identifiers is not None else boss_identifier(item)
        position = recent_positions.get(identifier)
        if position is not None and position < len(recent_multipliers):
            weight *= recent_multipliers[position]
        weights.append(weight)
    return weights


def secrets_choice(
    population: Sequence[Any],
    weights: Sequence[float],
    k: int = 1,
    *,
    factor: int = 10**6,
    rnd: Optional[secrets.SystemRandom] = None,
) -> List[Any]:
    if len(population) != len(weights):
        raise ValueError("population과 weights의 길이가 같아야 합니다.")
    if not population:
        raise ValueError("선택할 항목이 없습니다.")

    if rnd is None:
        rnd = secrets.SystemRandom()

    int_weights = []
    for weight in weights:
        if weight < 0:
            raise ValueError("가중치는 음수일 수 없습니다.")
        scaled_weight = int(round(weight * factor))
        int_weights.append(max(1, scaled_weight) if weight > 0 else 0)

    cumulative_weights = list(accumulate(int_weights))
    total = cumulative_weights[-1]
    if total <= 0:
        raise ValueError("전체 가중치가 0 이하이면 선택할 수 없습니다.")

    result = []
    for _ in range(k):
        roll = rnd.randrange(total)
        index = bisect.bisect_right(cumulative_weights, roll)
        result.append(population[index])
    return result


def load_history(path: Path) -> List[str]:
    if not path.exists():
        return []

    with path.open("r", encoding="utf-8") as file:
        history = yaml.safe_load(file)
    if not isinstance(history, list) or not all(
        isinstance(identifier, str) for identifier in history
    ):
        raise ValueError(f"보스 기록 형식이 올바르지 않습니다: {path}")
    return history


def main() -> None:
    with CONFIG_PATH.open("r", encoding="utf-8") as file:
        config = yaml.safe_load(file)

    recent_multipliers = config.get(
        "recent_boss_weight_multipliers", [0.05, 0.12, 0.20, 0.40]
    )
    if not isinstance(recent_multipliers, list) or any(
        not isinstance(value, (int, float)) or isinstance(value, bool)
        or value <= 0 or value > 1
        for value in recent_multipliers
    ):
        raise ValueError(
            "recent_boss_weight_multipliers는 0 초과 1 이하의 숫자 목록이어야 합니다."
        )

    all_items = []
    identifiers = []
    for path in sorted(DATA_DIR.glob("Speedrun_Boss.yaml")):
        with path.open("r", encoding="utf-8") as file:
            items = yaml.safe_load(file)
        if not isinstance(items, list):
            raise ValueError(f"보스 데이터는 목록이어야 합니다: {path}")
        all_items.extend(items)
        identifiers.extend(
            boss_identifier(item, path.stem) for item in items
        )

    if not all_items:
        raise ValueError(f"보스 데이터를 찾을 수 없습니다: {DATA_DIR}")

    if len(identifiers) != len(set(identifiers)):
        raise ValueError("보스 데이터에 중복된 id가 있습니다.")

    history = load_history(HISTORY_PATH)
    weights = adjusted_weights(all_items, history, recent_multipliers, identifiers)
    selected_obj = secrets_choice(all_items, weights=weights, k=1)[0]

    history_limit = len(recent_multipliers)
    if history_limit:
        selected_index = next(
            index for index, item in enumerate(all_items) if item is selected_obj
        )
        history.insert(0, identifiers[selected_index])
        history = history[:history_limit]
    else:
        history = []
    with HISTORY_PATH.open("w", encoding="utf-8") as file:
        yaml.safe_dump(history, file, allow_unicode=True, sort_keys=False)

    ko_value = selected_obj.get("ko")
    ko_text_value = selected_obj.get("ko_text")
    en_value = selected_obj.get("title")
    if ko_value:
        print(f"랜덤 보스: {ko_value}")
    elif ko_text_value:
        print(f"랜덤 보스: {ko_text_value}")
    elif en_value:
        print(f"랜덤 보스: {en_value}")
    else:
        raise ValueError(f"선택한 보스에 출력할 이름이 없습니다: {selected_obj!r}")


if __name__ == "__main__":
    main()
