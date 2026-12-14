import json
from pathlib import Path

import yaml


BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"


def main() -> None:
    sources = [BASE_DIR / "config.json", *sorted(DATA_DIR.glob("*.json"))]
    missing_sources = [path for path in sources if not path.is_file()]
    if missing_sources:
        raise FileNotFoundError(
            "변환할 JSON 파일을 찾을 수 없습니다: "
            + ", ".join(str(path) for path in missing_sources)
        )

    outputs = [path.with_suffix(".yaml") for path in sources]
    existing_outputs = [path for path in outputs if path.exists()]
    if existing_outputs:
        raise FileExistsError(
            "기존 YAML 파일을 덮어쓰지 않습니다: "
            + ", ".join(str(path) for path in existing_outputs)
        )

    converted = []
    for source, output in zip(sources, outputs):
        with source.open("r", encoding="utf-8") as file:
            data = json.load(file)
        converted.append((output, data))

    for output, data in converted:
        with output.open("x", encoding="utf-8") as file:
            yaml.safe_dump(data, file, allow_unicode=True, sort_keys=False)
        print(f"변환 완료: {output.relative_to(BASE_DIR)}")

    print("원본 JSON 파일은 백업으로 보존했습니다.")


if __name__ == "__main__":
    main()
