import json, glob, bisect, secrets
from itertools import accumulate
from typing import List, Any, Optional

import yaml

def secrets_choice(
    population: List[Any],
    weights: List[float],
    k: int = 1,
    *,
    factor: int = 10**6,
    rnd: Optional[secrets.SystemRandom] = None
) -> List[Any]:
    if rnd is None:
        rnd = secrets.SystemRandom()

    # 정수화
    int_weights = [int(round(w * factor)) for w in weights]

    # 누적 가중치
    cum_weights = list(accumulate(int_weights))
    total = cum_weights[-1]
    if total <= 0:
        raise ValueError("전체 가중치가 0 이하이면 선택할 수 없습니다.")

    result = []
    for _ in range(k):
        r = secrets.randbelow(total)   # 0 ≤ r < total
        idx = bisect.bisect_right(cum_weights, r) # population와 weights가 같은 길이인 것을 보장
        result.append(population[idx])
    return result

# 기존 system 랜덤
''' 
sysrand = random.SystemRandom()

def sysrandom_choice(population, weights, k=1):
    cum_weights = list(accumulate(weights))
    total = cum_weights[-1]
    if total <= 0:
        raise ValueError("총 가중치가 0 이하이면 선택 불가")

    result = []
    for _ in range(k):
        # 0 ≤ r < total  (float)
        r = sysrand.random() * total            # sysrand.random() → [0,1)
        idx = bisect.bisect_right(cum_weights, r)
        result.append(population[idx])

    return result
'''

# ① YAML 파일 읽기
with open('data/Category_Playable_Characters_ko.yaml', 'r', encoding='utf-8') as f:
    items = yaml.safe_load(f)          # items는 list

item_ids = [obj.get('id') for obj in items]
if any(not isinstance(item_id, int) or isinstance(item_id, bool) for item_id in item_ids):
    raise ValueError("캐릭터 데이터에 id가 없거나 올바르지 않습니다.")
if len(item_ids) != len(set(item_ids)):
    raise ValueError("캐릭터 데이터에 중복된 id가 있습니다.")

# ② 가중치 리스트 생성 (가중치가 없으면 기본값 1)
weights = [obj.get('weight', 1) for obj in items]

# secret 을 이용한 random
selected_obj = secrets_choice(items, weights=weights, k=1)[0]

# 시스템 random
# selected_obj = sysrandom_choice(items, weights=weights, k=1)[0]

# 일반 random
# selected_obj = random.choices(items, weights=weights, k=1)[0]

# ④ `ko` 필드만 뽑아 출력
ko_value = selected_obj.get('ko')
ko_text_value = selected_obj.get('ko_text')
en_value = selected_obj.get('title')

if ko_value:
    print(f"랜덤 캐릭터: {ko_value}")
elif ko_text_value:
    print(f"랜덤 캐릭터: {ko_text_value}")
elif en_value:
    print(f"랜덤 캐릭터: {en_value}")
else:
    print(f"값이 없습니다.")
    print(json.dumps(selected_obj, ensure_ascii=False, indent=4))

# os.system("pause")
# input("작업 완료 – 엔터 키를 눌러 종료...")