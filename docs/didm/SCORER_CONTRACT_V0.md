# DIDM-2 채점기 계약 V0 (`didm-judgement-v0`)

- 작성: DIDM_DEV 세션, 2026-11-24. 코드: `core/didm/llm/judgement.py`, `core/didm/llm/scorer.py`. 시험: `tests/didm_contract_acceptance.py` (네트워크·모델 호출 없음).
- 이 문서는 **형식**만 정합니다. 문턱·모수는 `docs/didm/PREREG_V0.md`(동결)가 정하고, 레코드 형식은 `docs/didm/SCORE_SCHEMA_V0.md`가 정합니다. `core/didm/llm/schema.py`는 이 작업에서 바꾸지 않았습니다.

## 1. 왜 둘로 나누나

`didm-score-v0` 레코드에는 언어 모델이 만들 수 없는 값이 있습니다 (참신성 모형 출력, 원출처 묶음, 신뢰 상태, 시장 확인, 수신 시각). 그래서 모델이 내는 부분을 **판단(judgement)** 으로 따로 정하고, 레코드는 DIDM이 조립합니다. LLM, 자체 LLM, FinBERT, Loughran-McDonald 사전이 모두 같은 판단 형식을 내므로 같은 자로 비교할 수 있습니다 (사전등록 6절 절제 순서).

```
ScoreRequest ─▶ Scorer.judge() ─▶ 판단(JSON) ─▶ validate_judgement()
                                                     │
참신성·군집·신뢰·시장 확인·저장소 시각 ─────────────▶ assemble_record() ─▶ validate_record() ─▶ ScoreRecord
```

## 2. 채점기가 받는 것: `ScoreRequest`

| 필드 | 값 |
|---|---|
| `article_id` | 식별자 |
| `language` | `en` / `ko` |
| `title` | 비어 있지 않은 문자열, 500자 이하 |
| `body` | 비어 있지 않은 문자열 (200,000자 이하) 또는 null (제목만 오는 수집원). 글이 없으면 `""`가 아니라 null |
| `target_kind`, `entity_id` | 레코드와 같음. `none`이면 `entity_id`는 null |
| `entity_name` | 모델에 보여 주는 이름. 종목명을 가린 프롬프트면 가린 값 (사전등록 5절 4번). `none`이면 null |

기사 글은 요청 안에서만 쓰이고 판단·레코드·거부 기록에는 들어가지 않습니다.

**본문 규칙 (2026-12-01, DIDM-S2/b).** 공시 첨부 보도자료처럼 긴 본문도 같은 필드로 받습니다.

- 길이 상한은 글자 수 기준이고 (제목 500, 본문 200,000) 이 계약이 정한 값입니다 (등록값 아님). 넘으면 **자르지 않고 거부**합니다 — 잘린 글을 전체인 것처럼 채점하지 않기 위해서입니다. 나눠서 채점할지는 래퍼 쪽 결정이고 그때는 조각마다 다른 `article_id`를 씁니다.
- 글은 UTF-8로 쓸 수 있어야 하고 (잘못 풀린 바이트에서 생기는 짝 없는 대리 문자 거부) NUL이 없어야 합니다. 그 밖의 글자는 바꾸지 않고 그대로 채점기에 줍니다 (정규화·공백 정리 없음).
- 거부 사유는 필드 이름과 규칙만 말합니다 (글의 내용·길이를 싣지 않음).
- `ScoreRequest`를 출력해도 (`repr`, 로그, 오류 문구) 제목과 본문은 나오지 않습니다.
- 채점기 래퍼가 지킬 것: `SchemaError`가 아닌 예외는 실행 실패로 그대로 올라가므로 **예외 문구에 기사 글이나 모델 출력을 넣지 않습니다.** `SchemaError`로 올린 것은 고정 사유 하나로만 세고 문구는 버립니다.

## 3. 채점기가 내는 것: 판단 9개 필드

모르는 필드가 있거나, 필드가 빠지거나, 범위를 벗어나면 **고치지 않고 거부**합니다 (`JudgementError`, `SchemaError`의 하위). 검증에는 **요청이 꼭 필요합니다** (`validate_judgement(raw, request)`): 레코드의 대상은 언제나 DIDM이 물은 대상이고 모델이 고른 대상이 아닙니다. 거부 사유는 규칙과 필드 이름만 담은 고정 문구이고 모델 출력 값은 들어가지 않습니다 (기사 글이 사유에 섞이지 않게).

| 필드 | 형식 | 규칙 |
|---|---|---|
| `judgement_version` | `didm-judgement-v0` | 다르면 거부 |
| `article_id` | 식별자 | 요청 값과 같아야 함 |
| `target_kind`, `entity_id` | 레코드와 같음 | 요청 값과 같아야 함 (다른 기사·다른 대상의 판단을 붙이지 않음) |
| `p_subject` | 0~1 | 대상이 기사의 주제일 확률, 보정 전 원값. 대상이 없으면 0 |
| `event_type` | 15개 값 중 하나 | `event_type_probs`에서 확률이 가장 큰 키. 정확히 같은 값의 동률일 때만 그중 하나를 고를 수 있음 (오차 허용 없음) |
| `event_type_probs` | 15개 키 전부 | 각 0~1, 합 1 (오차 1e-6) |
| `direction_probs` | [P(+1), P(−1), P(0)] | 각 0~1, 합 1 (오차 1e-6). 보정 전 원값. **float64로 정규화하기를 권장**합니다: float32 소프트맥스는 합이 3e-8쯤 어긋나는데, 허용치 1e-6 안이라 판단으로는 유효하지만 아래 5절의 무보정 조립에서는 거부됩니다 |
| `claim_status` | `reported` / `confirmed` | 정답 집합 `GoldLabel.claim_status`와 같은 값 |

자유 서술 (근거 문장 등)은 받지 않습니다.

## 4. 채점기 자체 정보: `ScorerInfo`

모델 출력이 아니라 채점기 래퍼가 고정값으로 줍니다: `model_version` (고정 스냅샷 ID, `MODEL_CUTOFFS.md`의 키), `prompt_sha256` (프롬프트가 없는 채점기는 고정 설정 글의 해시), `temperature` (0이 아니면 거부, 사전등록 5절 7번).

## 5. 레코드 17개 필드의 출처

| 출처 | 필드 |
|---|---|
| DIDM 조립 (`Assembly`의 `ASSEMBLY_FIELDS`) | `record_id`, `source_id`, `published_at`, `received_at`, `relevance_0_100`, `novelty_0_100`, `origin_cluster_id`, `p_credibility`, `market_confirmation` |
| 조립 때 계산 | `ess_like_0_100`, `uncertainty_entropy` (보정된 `direction_probs`에서) |
| 판단에서 복사 | `target_kind`, `entity_id`, `event_type`, `direction_probs` (보정기를 주면 보정된 값) |
| `ScorerInfo` | `model_version`, `prompt_sha256` |

- `Assembly`에는 위 9개 값 말고 그 값들을 계산한 대상 (`article_id`, `target_kind`, `entity_id`)도 들어갑니다. 판단과 다르면 `assemble_record`가 거부합니다 (다른 기사·다른 종목의 참신성·관련성 값이 붙는 것을 막음).
- 너무 큰 정수처럼 실수로 바꿀 수 없는 숫자: 판단 단계 (`run_scorer`)에서는 거부로 세고 묶음은 계속됩니다. 조립 단계 (`assemble_record`)는 `OverflowError` 대신 `JudgementError` (`SchemaError`의 하위)를 올립니다. 여러 건을 조립할 때는 `assemble_batch`가 조립하지 못한 건을 고정 사유로 세고 나머지를 계속합니다.
- **검증을 거친 판단만 조립됩니다.** `validate_judgement`가 돌려준 객체에는 그 값에 묶인 표식이 있고, 손으로 만든 `Judgement`나 `dataclasses.replace`로 고친 사본은 `assemble_record`가 거부합니다 (요청 대조와 합 검사를 건너뛴 판단이 레코드가 되지 않게; 보안 경계가 아니라 호출 실수를 막는 장치). 표식은 JSON 형식 (9개 필드)에 들어가지 않습니다.
- **원값이 레코드에 그대로 들어가는 길 (보정기 없는 조립)** 에서는 레코드 스키마의 더 엄격한 조건 P(+1) + P(−1) ≤ 1 (오차 1e-9)이 적용됩니다. `run_scorer(..., calibrated=False)`는 이 조건에 걸리는 판단을 미리 거부로 세므로 (사유 고정 문구 `p_positive + p_negative exceeds 1`), 남긴 판단은 모두 조립됩니다. `calibrated=True`면 원값에는 1e-6만 적용합니다 (보정기가 벡터를 바꾸므로).
- 거부 사유는 규칙마다 고정 문구 하나입니다 (빠진 키 목록이나 값에 따라 갈라지지 않음). 채점기 래퍼가 스스로 `SchemaError`를 올리면 그 글은 저장하지 않고 `scorer raised a schema error` 하나로 셉니다.
- `p_subject`는 레코드에 그대로 들어가지 않습니다. 관련성 모형 (사전등록 4.1절, y = `is_subject`)의 설명변수이고, `relevance_0_100`은 그 모형의 출력입니다.
- 보정: `assemble_record(..., calibrate_direction=함수, calibration_version="...")`. 보정기 없이 조립하면 원값이 들어가고 곁기록의 `calibration_version`이 `uncalibrated`입니다 (보정 전 확률은 순위로만, 사전등록 1절 A3).
- **알려진 틈:** 사전등록 5절 7번은 보정 지도 버전을 기록마다 남기라고 하는데 `didm-score-v0`에는 그 필드가 없습니다. 지금은 `Assembled.calibration_version`으로 레코드 옆에 둡니다. 레코드 필드로 넣는 것은 새 스키마 버전입니다 (미결, 메인 판단).

## 6. 다른 저장소·다른 언어에서 쓰기

`docs/didm/schema/didm-judgement-v0.schema.json`, `didm-score-v0.schema.json` (JSON Schema 2020-12). 코드에서 만들어 내며 손으로 고치지 않습니다.

```
python -B -m tools.didm.export_schema            # 다시 만들기
python -B -m tools.didm.export_schema --check    # 코드와 같으면 종료 코드 0
```

식별자·해시 규칙은 **끝 고정(`$`)과 선읽기 없이** 내보냅니다: 첫 글자 패턴 `^[A-Za-z0-9]`, 금지 글자 `not {pattern: [^A-Za-z0-9_.:/-]}`, 길이 1~128 (해시는 금지 글자 `[^0-9a-f]`, 길이 64). 정규식 엔진마다 `$`와 선읽기의 동작이 달라서입니다 (파이썬·자바는 `$`가 끝 줄바꿈 앞에서도 맞고, Go는 선읽기를 지원하지 않음). 시험이 이 세 부분을 파이썬 검증기와 글자 단위로 대조합니다. 미검증: 파이썬 밖 엔진에서의 실제 실행 (이 세션에는 Go·자바가 없음).

JSON Schema로 쓸 수 없는 규칙 (합 1, ESS·엔트로피 일치, 요청과 같은 대상, 최대 확률 유형)은 파일의 `x-didm-cross-field-rules`에 글로 적혀 있고, 판정 기준은 파이썬 검증기와 적합성 예시입니다.

## 7. 적합성 예시

`tests/fixtures/didm/conformance/accept/` 15개 (레코드 6, 판단 9), `reject/` 57개 (레코드 25, 판단 32). 2026-12-01에 공시 본문 예시 8개 추가 (적합 2: 영문 8-K·한국어 공시의 첨부 본문을 읽은 판단 / 거부 6: 본문을 인용한 판단, 빈 본문·공백 본문·NUL·문자열 아닌 본문, 공시 주체가 아닌 다른 회사에 대한 판단). 거부 예시마다 `expect` (오류 글의 일부)와 `json_schema_detects` (JSON Schema만으로 잡히는지)가 있습니다. 판단 적합 예시에는 **기대 레코드 (`expected_record`)** 가 있어 조립 결과를 필드 하나하나 비교합니다 (기대값은 예시 생성 스크립트가 공식으로 따로 계산한 값이고 조립 함수를 부르지 않음). 경계 예시: 합이 1에서 5e-7·9e-7 벗어난 것은 통과, 1.2e-6·2e-6 벗어난 것은 거부 (1보다 큰 쪽과 작은 쪽 모두); float32 소프트맥스 벡터는 보정 길에서 통과하고 무보정 길에서 거부 (`uncalibrated_expect`). 글은 모두 합성입니다. 새 채점기는 이 예시를 통과해야 합니다.

```
python -B -m unittest tests.didm_contract_acceptance tests.didm_schema_acceptance
```

2026-11-24 (두 번째 검토 반영 뒤): 계약 52 + 스키마 26 통과.
