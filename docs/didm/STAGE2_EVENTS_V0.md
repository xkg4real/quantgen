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
| `--time-basis` | `live` (기본, 받은 시각까지 따짐) / `replay` (과거 재현, 공개 시각만 따짐) — 8절 |
| `--out` | `.csv` 또는 `.json`, **저장소 밖**만 허용 |
| `--answers-out` | OpenDART 조회공시 답변·해명 표 (9절), `.csv`/`.json`, 저장소 밖 |

출력: `stage2 events (live|replay): edgar_filings N, edgar_untyped N, opendart_filings N, opendart_untyped N, opendart_inquiry_answers N, events N, gdelt_mentions N, groups N -> 파일`.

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

`live_as_of(t)` / `--as-of t`는 `visible_at ≤ t`인 것만 씁니다 → **공개 전이나 받기 전의 조회에는 그 행이 보이지 않습니다** (시험: 공개 1초 전, 공개 뒤 받기 전, 날짜 단위 23시간 뒤 모두 안 보임). 과거 연구의 "+1 거래일" 지연 (PREREG 5절 1항)은 DIDM_DEV가 이 표 위에서 적용합니다.

## 4. 묶기 (메인 결정 2026-11-24, 제안서 질문 14)

- 같은 (대상, 유형)이고 `first_public_at`이 묶음의 첫 항목에서 **7일 이내 (7일 정각 포함)** 면 한 묶음. 7일 + 1초는 새 묶음.
- GDELT 언급: 호출자가 유형을 주면 (`type_of`) 공시와 똑같이 묶이고 **첫 보도가 묶음을 열 수 있음**. 유형이 없는 언급은 같은 대상의 열린 묶음 (첫 항목 뒤 7일 안) 중 가장 이른 것에 붙고, 묶음을 열지 않음 (붙을 곳이 없으면 버림).
- 같은 공시·같은 유형이 두 번 들어오면 (수집 두 번) 한 번만 셈.
- `--as-of`를 주면 그때 보이던 것만으로 묶음 (나중에 알게 된 공시가 묶음의 첫 시각을 앞당기지 않음).

## 5. 표 열 (본문·제목 없음)

`group_id`, `entity_id`, `event_type`, `first_public_at`, `first_known_at`, `first_visible_at`, `time_basis` (`live`/`replay`), `filings`, `gdelt_mentions`, `sources`, `origin_ids` (accession / rcept_no; DS-14 전 이름은 `refs`), `codes` (맞은 8-K 항목 / 보고서명 조각), `amendment_only`. 회사 이름·보고서 제목·기사 제목은 넣지 않음 (시험 확인).

## 6. 미검증

- OpenDART 보고서명 규칙 (`EVENT_RULES_V0` 3절 전부 미검증) — 실측 뒤 고침.
- OpenDART 조회공시 답변·해명의 이름 형식과 입장 표기 (`EVENT_RULES_V0` 3.1절, 2차 출처·미검증) — 9절.
- GDELT 유형 (`type_of`)은 아직 규칙 없음 → 지금은 유형 없는 언급으로만 붙음. 유형 규칙은 DIDM_DEV와 정할 일.
- 별칭 사전은 아직 없음 (SAMPLE_EXPANSION 8절) → `--aliases`는 손으로 만든 JSON.

## 7. GDELT 연결과 유형 (DS-12, 2026-12-01)

- **별칭 사전:** 새 형식을 만들지 않고 DIDM_DEV의 `core/didm/entities/linker.py` `Alias` 구조를 그대로 씁니다. 파일은 그 필드 이름 그대로의 JSON 목록: `[{"alias": …, "entity_id": …, "target_kind": "firm"|"macro", "valid_from": "YYYY-MM-DD", "valid_to": "YYYY-MM-DD" 또는 null}]` (`stage2_events.aliases_from_records`). 회사 별칭의 `entity_id`는 사건 표와 같은 `cik:…` / `dart:…`여야 합니다 (아니면 거부). **실제 사전은 저장소 밖** (소유자·공개 출처에서 만든 파일); 저장소에는 시험 안의 합성 예시뿐.
- **연결:** `Linker`를 고치지 않고 그대로 부릅니다 — 제목 (`page_title`)과 GKG 조직 이름 (태그)만, 그 행의 공개일 기준 사전으로. 그래서 Linker 규칙이 그대로 적용됩니다: 유효 기간 밖 별칭 안 씀 (사명 변경), 같은 날 두 대상이 가진 별칭은 어느 쪽에도 안 붙음 (동명이인), 4자 이하·전부 대문자 별칭 (티커)은 대소문자까지 같아야 함, 낱말 경계 (약칭 "Example"은 "Example Holdings"가 아님). 본문·첫 문단은 없음 (GDELT는 주지 않음).
- **유형:** 언급마다 `event_rules.gkg_type(테마, 대상 종류)` (`EVENT_RULES_V0` 4절). 유형이 없으면 무유형 언급.
- **시점:** 언급의 `visible_at` = max(파일 시각, 받은 시각) 그대로 (3절). 별칭 유효 기간도 행의 공개일로 판단하므로 나중에 생긴 별칭으로 과거 기사를 잇지 않습니다.
- 명령: `--aliases <별칭 JSON>`을 주면 `--from`~`--to` 창의 GKG 행을 이 방식으로 잇습니다 (예전 `{{별칭: id}}` 형식은 더 이상 받지 않음).
- Linker에서 고칠 곳은 발견하지 못했습니다 (DIDM_DEV 몫, 수정 안 함). 참고: GKG 조직 이름은 소문자로 오므로 티커처럼 대소문자가 맞아야 하는 짧은 별칭은 태그에서 거의 안 맞습니다 (정밀도 쪽으로 안전).

## 8. 과거 재현 시각과 원출처 번호 (DS-14, 2026-12-01)

- 배경: DIDM_DEV의 공시형 합성 세계 (DIDM-S2/b, `E2E_V0.md` 2.2절)에서 두 가지가 드러남. ① 서식 제목이 겹쳐 제목 유사도로 묶으면 다른 공시가 한 묶음이 됨 → 공시는 접수번호를 원출처 (`origin_id`)로 씀. ③ 나중에 모은 과거 공시는 `known_at` (수집 시각)이 공개 몇 년 뒤라 실시간 규칙으로는 과거 결정을 재현할 수 없음.

### 8.1 두 시간 기준 (이름부터 구분, 섞으면 거부)

| 기준 | 만들 때 | 읽기 | `visible_at` |
|---|---|---|---|
| 실시간 `live` (기본) | `edgar_events(rows)` | `live_as_of(items, t)` | max(`known_at`, 공개 기준) |
| 과거 재현 `replay` | `edgar_events(rows, basis="replay")` (OpenDART·GDELT도 같음) | `replay_as_of(items, t)` | 공개 기준 = `available_at` (`known_at`은 남기되 쓰지 않음) |

- `available_at(row)` (공시 행): EDGAR acceptanceDateTime이 있으면 그 시각 그대로 (초 단위). 날짜만 있으면 (acceptance 없는 EDGAR, OpenDART `rcept_dt` 전부) **다음 날 00:00 (뉴욕 / 서울)** — 3절의 날짜 단위 +1일과 같은 규칙. GDELT는 15분 파일 시각 (DS-10 `gdelt_files.available_at`).
- 거부 (`Stage2Error`): `live_as_of`에 재현 항목, `replay_as_of`에 실시간 항목, `group`·`filing_articles`에 두 기준을 섞은 입력, 알 수 없는 기준 이름. 기준을 말하지 않는 일반 `as_of`는 없앰.
- 시험 (`tests/didm_stage2_replay_acceptance.py`): 2026년에 모은 2024년 공시를 재현 읽기는 공개 직후부터 보고 실시간 읽기는 못 봄 / 재현 읽기도 나중 공시는 못 봄 (묶음 포함) / acceptance 1초 전 안 보임 / OpenDART 접수일 23:59:59 KST 안 보임, 다음 날 00:00 KST 보임 / 날짜만 있는 EDGAR 뉴욕 자정 경계 / 섞기 거부.
- **생존 편향:** 과거 재현은 사후 수집이라, 수집 전에 정정·철회·삭제된 공시는 빠졌을 수 있습니다. 재현 읽기는 "그때 있었던 것"이 아니라 "수집할 때까지 남아 있던 것 중 그때 공개된 것"만 봅니다. 이 편향은 이 코드로 고칠 수 없으므로 결과 해석에 적어야 합니다.
- 표본 계획 3절의 "다음 거래일 시가"는 시장 반응 창을 맞추는 규칙이라 이 표 위에서 (DIDM_DEV 쪽) 적용합니다. 여기의 `available_at`은 "볼 수 있었던 가장 이른 시각"입니다.

### 8.2 DIDM에 넘기는 공시 한 건 (`filing_articles`)

- 사건 목록 → 공시마다 `FilingArticle` 하나: `article_id` (`sec-edgar:<accession>` / `opendart:<rcept_no>`), **`origin_id` (접수번호)**, `source_id`, `entity_id` (`cik:`/`dart:`), `event_types` (우선순위 순), `published_at`, `received_at` (= 그 기준의 `visible_at`), `time_basis`, `amendment`. 같은 공시를 두 번 모아도 한 건.
- 필드 이름은 DIDM 파이프라인 (`core/didm/sim/pipeline.run`의 `articles`)과 같습니다: `article_id`, `received_at`, `published_at`, `origin_id` (DIDM-S2/b, cf2c946). 제목·본문·출처 등급·입장·공식 여부는 DIDM 몫 (제목·본문은 호출자가 메모리로만 가져옴, 여기 저장 안 함).
- 계약 시험: 이름 일치, `judgement.validate_request`가 `article_id`·`entity_id`를 받음, `pipeline.record_id` 형식, 표의 `origin_ids` 열. DIDM 파일은 읽기만 했습니다.

## 9. 조회공시 답변·해명 공시 분리 (DS-15, 2026-12-01)

- 메인 결정 (2026-12-01): 부인한 풍문이 M&A·소송 사건이 되던 것을 고침. 규칙은 `EVENT_RULES_V0` 3.1절, 코드는 `event_rules.inquiry_answer` (이름 → 입장) + `stage2_events.inquiry_answers` (행 → 출력), 시험 `tests/didm_inquiry_answers_acceptance.py`.
- **사건 표 밖:** `opendart_events`는 답변 행을 건너뜀 (사건도 아니고 `opendart_untyped`에도 안 셈). 명령 출력에 `opendart_inquiry_answers N`으로 따로 셈.
- **출력 `inquiry_answers`** (`--answers-out`, `answer_rows`): `origin_id` (rcept_no), `entity_id` (`dart:`), `stance` (`confirmed`/`denied`/`undetermined`/`unknown`), `has_gist`, `refile_by`, `amendment`, `first_public_at`, `available_at` (접수일 다음 날 00:00 KST), `first_known_at`, `visible_at`, `time_basis`. 보고서명·풍문 요지 글자는 없음.
- **시간:** 공시 사건과 같은 규칙과 두 기준 (8절). `live_as_of`/`replay_as_of`로 읽고 섞으면 거부. `--as-of`를 주면 답변 표도 그 시각까지 보이던 것만.
- **DIDM과의 경계:** 이 출력은 DIDM에 아직 연결하지 않았습니다. DIDM_DEV의 판단 v1에 `stance`가 승인되면 DIDM_DEV가 이 표를 소문·부인 신뢰 갱신 입력으로 씁니다 (어느 사건·소문과 잇는지, `unknown`·`undetermined`를 어떻게 셀지, 재공시를 어떻게 다룰지는 DIDM_DEV 규칙). 이 세션은 `core/didm/llm`·`sim`·`entities`를 고치지 않았습니다.
