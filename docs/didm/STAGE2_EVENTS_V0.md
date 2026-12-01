# Stage 2 사건 표 V0 (DS-11, 2026-12-01)

- 작성: DATA_SOURCE 세션 (메인 지시 DS-11). 코드: `core/didm/ingest/stage2_events.py` (규칙), `tools/didm/stage2_events.py` (명령), 시험: `tests/didm_stage2_events_acceptance.py` (합성 행·파일, 네트워크 없음).
- 근거: `STAGE2_EVENT_SAMPLE_PLAN_2026-11-24.md` (D15), `EVENT_RULES_V0.md` (DS-9), `GDELT_FILES_V0.md` (DS-10). 표본 경로 (GDELT + EDGAR 8-K + OpenDART)는 소유자 답 (OA-62) 전까지 메인의 되돌릴 수 있는 결정 → **공급원마다 어댑터를 따로** 둠 (`edgar_events`, `opendart_events`, `gdelt_mentions`). 답이 바뀌면 해당 어댑터만 빼면 됨.

## 1. 명령

```
python -m tools.didm.stage2_events --data-dir "$env:LOCALAPPDATA\QUANTGEN\didm" --out "$env:LOCALAPPDATA\QUANTGEN\didm\stage2_events.csv"
```

| 선택 | 뜻 |
|---|---|
| `--data-dir` | 수집 저장소 (읽기만; `sec-edgar`, `opendart`, `gdelt-gkg2` 행만 읽음) |
| `--edgar-file`, `--opendart-file` | 소유자가 내려받은 EDGAR submissions JSON / OpenDART list.json (호출 없음). 파일 행의 "알게 된 시각" = 파일 수정 시각 |
| `--aliases` | GDELT GKG 행을 대상에 잇는 별칭 JSON `{"별칭": "cik:…" 또는 "dart:…"}` (없으면 GDELT 안 씀) |
| `--from`, `--to` | 공개 시각 범위 (기본 2015-01-01 ~ 2024-12-31) |
| `--as-of` | 그 시각의 결정이 볼 수 있었던 것만으로 표를 만듦 |
| `--out` | `.csv` 또는 `.json`, **저장소 밖**만 허용 |

출력: `stage2 events: edgar_filings N, edgar_untyped N, opendart_filings N, opendart_untyped N, events N, gdelt_mentions N, groups N -> 파일`.

## 2. 사건 (공시 → 사건)

- 유형: `EVENT_RULES_V0` 규칙 (`event_rules.hint_for_row`). 한 공시에 유형이 여럿이면 유형마다 한 줄, 우선순위 첫째가 `primary`. 유형이 없는 공시 (`none`)는 사건이 아니고 `*_untyped`로만 셈.
- 대상: `cik:<CIK>` (EDGAR), `dart:<corp_code>` (OpenDART) — 접두어로 두 번호 체계를 구분.
- 정정공시는 별개 사건 (`amendment`), 표에서는 그 묶음이 정정공시뿐이면 `amendment_only`.
- **제외 공급원:** `core/didm/ingest/terms.py`의 목록 (Alpaca·Massive·KRX)이나 출처가 없는 행이 들어오면 **거부** (조용히 거르지 않음). 명령은 처음부터 위 세 공급원만 읽음.

## 3. 시점 규칙

| 시각 | 값 |
|---|---|
| `first_public_at` | 8-K acceptance 시각 (초), 시각이 없으면 접수일 00:00 (뉴욕 / 서울); GDELT는 15분 파일 시각 |
| `known_at` | 저장소 received_at (파일 입력은 파일 수정 시각) |
| `visible_at` | max(`known_at`, 공개 기준) — 공개 기준 = 초 단위면 `first_public_at`, 날짜 단위면 `first_public_at` + 1일 (그날 몇 시에 나왔는지 모름) |

`as_of(t)` / `--as-of t`는 `visible_at ≤ t`인 것만 씁니다 → **공개 전이나 받기 전의 조회에는 그 행이 보이지 않습니다** (시험: 공개 1초 전, 공개 뒤 받기 전, 날짜 단위 23시간 뒤 모두 안 보임). 과거 연구의 "+1 거래일" 지연 (PREREG 5절 1항)은 DIDM_DEV가 이 표 위에서 적용합니다.

## 4. 묶기 (메인 결정 2026-11-24, 제안서 질문 14)

- 같은 (대상, 유형)이고 `first_public_at`이 묶음의 첫 항목에서 **7일 이내 (7일 정각 포함)** 면 한 묶음. 7일 + 1초는 새 묶음.
- GDELT 언급: 호출자가 유형을 주면 (`type_of`) 공시와 똑같이 묶이고 **첫 보도가 묶음을 열 수 있음**. 유형이 없는 언급은 같은 대상의 열린 묶음 (첫 항목 뒤 7일 안) 중 가장 이른 것에 붙고, 묶음을 열지 않음 (붙을 곳이 없으면 버림).
- 같은 공시·같은 유형이 두 번 들어오면 (수집 두 번) 한 번만 셈.
- `--as-of`를 주면 그때 보이던 것만으로 묶음 (나중에 알게 된 공시가 묶음의 첫 시각을 앞당기지 않음).

## 5. 표 열 (본문·제목 없음)

`group_id`, `entity_id`, `event_type`, `first_public_at`, `first_known_at`, `filings`, `gdelt_mentions`, `sources`, `refs` (accession / rcept_no), `codes` (맞은 8-K 항목 / 보고서명 조각), `amendment_only`. 회사 이름·보고서 제목·기사 제목은 넣지 않음 (시험 확인).

## 6. 미검증

- OpenDART 보고서명 규칙 (`EVENT_RULES_V0` 3절 전부 미검증) — 실측 뒤 고침.
- GDELT 유형 (`type_of`)은 아직 규칙 없음 → 지금은 유형 없는 언급으로만 붙음. 유형 규칙은 DIDM_DEV와 정할 일.
- 별칭 사전은 아직 없음 (SAMPLE_EXPANSION 8절) → `--aliases`는 손으로 만든 JSON.
