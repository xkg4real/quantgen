# DIDM_DEV 세션 인계 문서

- session: DIDM_DEV (https://claude.ai/code/session_016uB1jj8iv57xVbx6EbLLwq), 메인: QUANTGEN/MAIN (session_01H6RrzMUzF8vwK8xkX977mB)
- updated_at: 2026-12-02 02:30 KST
- 상태: **대기** (새 일 없음, 메인 알림 2026-12-01). 브랜치 head `69db33b5`, 미커밋 변경 없음.
- work_branch: `claude/didm-dev-20261124` (main b872d8c에서 시작), work_commit: `69db33b5` (통합 ② `claude/integration2-20261124` @ 7d3338b를 98af9eef로 병합한 위)
- 수정 전용 브랜치: `claude/didm-contract-fixes-20261124` @ `feed288` (3626913에서, 통합 PR ①에 합쳐짐: 메인 703aa01)
- PR: 없음 (메인이 통합 PR로 묶음; 이 세션은 PR을 열지 않음). 원장은 메인이 씀.

## 0. 소유자 지시 원문 (2026-11-24, 메인 세션 전달)

> 기존의 OS확장, Payment, Data Sourcing과 더불어 DIDM 개발, 그리고 아래에서 설명할 자체 LLM에 대한 세션도 하부 세션에 분리하여 추가해주세요.

데이터 수집은 DATA_SOURCE 세션, DIDM 모형은 이 세션, 자체 LLM은 QUANTGPT 세션.

## 1. 경계 (한 경로는 한 세션만)

이 세션: `core/didm/llm/**`, `core/didm/novelty.py`, 새 `core/didm/{sim,models,eval,calibration,credibility,entities,baselines}/`, 새 `tools/didm/` 스크립트, `tests/didm_{schema,novelty}_acceptance.py`와 새 `tests/didm_*`, `docs/didm/PREREG_V0.md`(동결, 고치지 않음)·`SCORE_SCHEMA_V0.md`·새 문서. `core/didm/{ingest,store}/**`, `data/didm/**`, 공유 파일(`runtime-smoke.yml`, `docs/compliance/*`, `requirements.txt`, `pyproject.toml`)은 직접 고치지 않음.

## 2. 한 일

| ID | 상태 | 커밋 | 검사 |
|---|---|---|---|
| DIDM-2 채점기 계약 | 끝 | ba28b02, 검토 수정 feed288 | `python -B -m unittest tests.didm_contract_acceptance tests.didm_schema_acceptance` → 43 + 26 OK; `python -B -m tools.didm.export_schema --check` → 종료 0; schema.py 변경 없음 |
| DIDM-3/a 마감일 규칙 코드·표 | 끝 | 3626913, 검토 수정 feed288 | `tests.didm_cutoffs_acceptance` 24 OK |
| DIDM-3/b 표 채움 (출처 페이지 직접 확인) | 끝 | e01bb08 | 35행 중 33행 검증됨; Qwen3·자체 LLM 미검증 |
| 통합 PR ① 검토 지적 12건 | 끝 | feed288 → 4f38621로 개발 브랜치에 합침 | 변형 25개 중 생존 0 |
| DIDM-4 Stage 0 모의실험 | 시도 1회 끝, **판정 REVISE** | 6aaba25(격자 선커밋), 325fad7, 72edc0f | `tests.didm_stage0_acceptance` 34 OK; `python -B -m tools.didm.stage0_report --seed 20261124 --out <저장소 밖> --workers 4` 두 번 → 출력 동일, `STAGE0: REVISE` |
| DIDM-5 Stage 1 측정 도구 | 끝 (도구만; **Stage 1 자체는 미실행**, 정답 집합 없음) | fc4b830 | `python -B -m unittest tests.didm_stage1_acceptance` → 29 OK (합성 표시만); 변형 19개 중 생존 0 |
| DIDM-4/b 사전등록 V0.1 제안서 + 탐색 검정력 | 끝 (**미적용**, 소유자 답 대기: 질문 6개) | d11a52f, 64c74a7 | 등록 파일 무변경; `python -B -m tools.didm.stage0_explore --out <저장소 밖> --workers 4` (시드 77020261124, 탐색 표시) |
| DIDM-2/2 후속 검토 지적 11건 (FRESH-1~11) | 끝 | b1d9eae | 계약 49 + 마감일 28 + 스키마 26 OK; 변형 17개 생존 0 |
| Stage 1 해석을 설정값 한 곳으로 + 제안서 8·9절 | 끝 | 91134bb | `tests.didm_stage1_acceptance` 30 OK |
| DIDM-8 시장 확인·거시 서프라이즈 | 끝 (합성 입력만) | c1929cc | `tests.didm_confirmation_acceptance` 20 OK; 변형 20개 생존 0 |
| DIDM-7 유사도·근접 중복 군집화·개체 연결 (첫 판) | 끝 (합성 사례만; 실제 정밀도·재현율 미측정) | b2d955c | `tests.didm_entities_acceptance` 23 OK; 변형 20개 생존 0 |
| DIDM-6 기준선 채점기 래퍼 | 라이선스 답 뒤 (설계 메모만: 제안서 9절) | — | — |
| 재확인 시험 빈틈 + 시장 확인 해석 설정값 + 제안서 0·10절 | 끝 | d71cd7d | 변형 9개 생존 0 |
| DIDM-9 신뢰 상태와 충격 구성 | 끝 (합성 사례만; 가중치는 임시값) | 1e7dbb9 | `tests.didm_credibility_acceptance` 22 OK; 변형 26개 생존 0 |
| DIDM-9 덧붙임: 검증을 거친 판단만 조립되는 표식, `assemble_batch` | 끝 | 7ed29b0 | 계약 52 OK; 변형 5개 생존 0 |
| DIDM-9/e2e 끝에서 끝까지 합성 실행 (배선 시험, 등록 실행 아님) | 끝 | 9b81479 | `python -B -m unittest tests.didm_e2e_acceptance` → 17 OK (약 16초); 변형 12개 생존 0 |
| DIDM-8/a 시장 확인 곁기록 `didm-confirmation-v0` (덧붙이기 전용) | 끝 | 0a1d6c9 | `tests.didm_confirmation_acceptance` 28 OK; 저장 래퍼는 DATA_SOURCE (DS-8) |
| DIDM-7/a 원출처 묶음 후보 줄이기 (MinHash 4×32, **선택 기능**, 기본값은 전수 비교) | 끝 | 088590d5 | `tests.didm_entities_acceptance` 28 OK; 전수 비교와 같은 묶음; 17,284건 42.0 → 11.0초; 변형 11개 생존 0 |
| DIDM-9/b 보정 지도를 끼운 끝에서 끝까지 배선 시험 | 끝 (판정 없음) | b5ecde46 | `tests.didm_e2e_acceptance` 24 OK (약 45초); 과신 채점기 오차 0.257 → 보정 후 0.100; 변형 9개 생존 0 |
| DIDM-9/c 유형 오판 민감도·사건 키 대안 (**탐색, 판정 아님**) | 끝 | f91c67f6 | `tests.didm_event_key_explore_acceptance` 4 OK; `python -B tools/didm/event_key_explore.py --out <저장소 밖> --seeds 3` |
| DIDM-S2/a 표본 경로 영향 메모 + 제안서 13절·질문 15~18 + 정답 집합 추출의 약관 거르기 | 끝 (문서, **미적용**) | afcd6d82 | `tests.didm_stage1_acceptance` 31 OK; 사전등록 무변경 |
| DIDM-S2/b 경로 B 배선: 요청 본문 규칙(제목 500·본문 200,000자, 빈 본문은 null), 본문 누출 시험, 공시 적합성 사례 8개, 공시형 합성 세계 | 끝 (배선 시험, 실제 공시를 받거나 저장하는 코드 없음) | cf2c946c | `tests.didm_filing_body_acceptance` 16 OK, 계약 52 OK; 변형 14개 생존 0 |
| DIDM-4/c Stage 0 시도 2회용 격자 초안 | 끝 (**미등록·미실행**, `power.py`·`ATTEMPTS` 무변경) | a4566516 | `tests.didm_stage0_acceptance` 38 OK |
| DIDM-5/b 주석 안내 공시용 절 초안 | 끝 (초안, 적용 전) | b5d0aeb1 | 문서 |
| DIDM-9/d 정정공시·다항목 공시 규칙을 설정값으로 (`FilingRules`, **기본값은 예전 동작**), 선택지 비교 표, 제안서 질문 19·20 | 끝 (규칙은 소유자 답 대기) | 613202b7 | `tests.didm_filing_rules_acceptance` 14 OK; 변형 15개 생존 0 |
| DIDM-5/c 공시용 정답 한 줄 합성 예시, 규칙 힌트별 주석자 κ 분리 (보고 전용, 판정 불변) | 끝 | e286cd4e | `tests.didm_stage1_acceptance` 36 OK |
| DIDM-S2/c 과거 공시 (자료 쪽 `FilingArticle`)를 한 가지 시간 기준 (live/replay)으로 실행기에 넣는 배선 | 끝 (합성 달력; 자료 쪽 모듈은 이 브랜치에 없음 → 필드 이름 고정값 대조, 시험 1개 건너뜀) | bedeb1d3 | `tests.didm_filing_replay_acceptance` 10 OK + 건너뜀 1; 변형 13개 생존 0 |
| DIDM-S2/d 결정 달력 (보이는 시각 → 세션 시가; `core/calendars` 읽기만; 범위 밖 거부), 실제 휴장표로 R2·R3 재확인 | 끝 (기본 경로 `cal=None`은 메인 환경에서 확인됨: 2026-11-25 14:30 UTC, 기대값과 같음) | 3e684e15 | `tests.didm_decision_calendar_acceptance` 21 OK; 변형 16개 생존 0 |
| 제안서 질문 21 (공시 레코드의 유형: 채점기 답 vs 규칙 힌트) + 탐색 계산 | 끝 (미적용) | 69db33b5 | `tests.didm_event_key_explore_acceptance` 7 OK |

개발 브랜치 전체 (2026-12-01, 통합 ② 병합 뒤): `tests/didm_*` 32개 모듈 (DATA_SOURCE 것 포함) 639 OK, 건너뜀 1 (약 83초). 등록된 ID 번호는 통합 브랜치 `docs/nautilus_bridge/REMAINING_WORK_2026-11-24.md` 2.2절 (DIDM-6 기준선 래퍼, 7 개체 연결·군집화, 8 시장 확인, 9 신뢰 상태·충격).

DIDM-5 문서: `docs/didm/STAGE1_TOOLS_V0.md` (재는 방법과 해석 5가지), `GOLD_SET_V0.md` (표본 규칙), `LABELLING_GUIDE_V0.md` (주석자 안내 초안), `SCORE_SCHEMA_V1_PROPOSAL.md` (보정 지도 버전 필드 제안, 미적용).

## 3. 열린 것

- **Stage 0 REVISE의 뜻** (`docs/didm/STAGE0_REPORT_V0.md`): θ₀·γ·ψ·η 통과. δ(지연 비중) 검정력 22%, φ(연결망) 11%, 신뢰 상태·연결망 없는 모형이 표본 밖에서 뚜렷이 지지 않음, HAR 월 계수 포함률 56%. 고칠 안은 `docs/didm/PREREG_V0_1_PROPOSAL_2026-11-24.md`에 질문 21개로 정리 (12절; 15~18은 표본 경로 S1~S4, 19·20은 공시 규칙 F1·F2, 21은 유형 출처 T1, 2026-12-01 추가; Stage 0 6개, Stage 1 해석·한국어 기준선 3개, 시장 확인 M1·M5 2개, 신뢰 상태 C1·C2·C9 3개) (메인 결정: 네 가지 모두 소유자 답 전에는 적용하지 않음, (다)도 포함). 답이 오면 승인 항목만 `PREREG_V0_1.md`로 옮기고 격자·규칙을 먼저 커밋한 뒤 Stage 0 시도 2회.
- 보정 지도 버전: 지금은 `Assembled.calibration_version` 곁기록. `didm-score-v1` 제안을 메인에 올림 (`docs/didm/SCORE_SCHEMA_V1_PROPOSAL.md`), 적용 시점은 메인 판단.
- Stage 1을 돌리려면 필요한 것 (소유자): 주석자 2명·판정자 지정, 표시 도구, 기사 본문을 주석자에게 보여 줄 권리 확인. 그 전에는 도구만 있음.
- 라이선스: FinBERT 가중치 CC BY-NC-SA 4.0, LM 사전 학술 무료·상업 별도 허가. 소유자 확인 대기, 그 전까지 연구 비교용으로만. 저장소·배포물에 두 파일 없음.
- Qwen3은 공개 학습 마감일이 없어 과거 검증 자격 없음 → 자체 LLM의 기반 모델 선택에 영향 (QUANTGPT에 전달됨).
- 공유 파일 중 source-review.json 기준선은 메인이 통합 PR에서 처리.
- 문구에 없어 정한 선택은 문서마다 번호로: 시장 확인 M1~M7 (`MARKET_CONFIRMATION_V0.md` 2절), 군집화·연결 E1~E5 (`ENTITIES_V0.md` 4절, E1·E2는 Stage 1 정답 집합으로 확인), 신뢰 상태 C1~C10 (`CREDIBILITY_V0.md` 3절). 판정이 달라지는 M1·M5·C1·C2·H1~H5는 설정값 한 곳에 있고 제안서 질문에 들어 있음.
- 사건 식별자 (메인 결정 2026-11-24): 대상 + 사건 유형 + 첫 보도 뒤 7일 창 (`core/didm/credibility/events.py`); 원출처 묶음은 사건 안 재게시 할인에만. 레코드의 `p_credibility`는 받은 시점 값이고 충격은 결정 시각 값을 다시 읽음.
- e2e에서 드러난 틈 6가지는 `docs/didm/E2E_V0.md` 4절 (시장 확인 표지를 둘 자리, 참신성·관련성 모형 미연결, 입장·공식 표시, 보정 없는 길, 묶음 속도, 유형 판단이 틀릴 때). v1 형식 제안은 `SCORE_SCHEMA_V1_PROPOSAL.md` 3.1절.
- 신뢰 가중치는 임시값 (`cred-placeholder-…`). 해결된 소문 집합이 생기면 `fit_weights`로 대체. 보도의 입장 (지지/반박)·공식 여부는 지금 호출자가 줌 (판단 형식에 필드 없음).
- `run_scorer`는 `calibrated=True/False`가 필수 (무보정이면 레코드의 1e-9 조건을 미리 검사).
- **표본 경로 (2026-12-01):** Massive·Alpaca·KRX 자료는 연구 표본·학습에 쓰지 않음 (`core/didm/ingest/terms.py`; 정답 집합 후보는 `sampling.candidates_from_rows`를 거침). 남는 경로 "공시 + GDELT 메타데이터"에서는 방향을 거의 알 수 없음 → `docs/didm/SAMPLE_PATH_IMPACT_2026-11-24.md`: 권고는 선택지 B (8-K 첨부 보도자료를 저장 없이 메모리에서만 채점) + Benzinga 견적 병행. 시장 반응 부호를 방향으로 쓰는 안은 θ₀가 순환이라 권하지 않음. 소유자 질문 15~18 대기.
- **DIDM 도입 순서 (소유자 결정, main `docs/product/Q_SCORE_V03.md`):** DIDM은 TRADEGEN에 먼저 구현. 이 세션은 `core/didm` 연구·검증 코드만 하고 `core/research/qscore.py`·분석 엔진·화면에 연결하지 않음.
- 사건 키는 그대로 (대상 + 유형 + 7일 창). 유형 오판이 10%면 여러 매체가 보도한 주장의 21~24%가 갈라짐 (탐색, `EVENT_KEY_SENSITIVITY_EXPLORE.md`). Stage 1 뒤 실제 혼동 행렬·사건 밀도로 다시 볼 것.
- 판단 v1 필드 제안 (`stance`, `speaker`, `stance_probs`): `SCORE_SCHEMA_V1_PROPOSAL.md` 3.2절, 미적용.
- 공시 규칙 권고는 정정공시 `drop`, 여러 항목 `primary` (`FILING_RULES_V0.md`) — 답 전까지 기본값 불변.
- 과거 공시 배선 뒤에 남은 것 (`E2E_V0.md` 2.3절): 결정 달력 (시장별 거래일·시각)이 없음, 레코드 유형을 채점기 답으로 둘지 규칙 힌트로 둘지, 조회공시 답변 (DS-15)을 신뢰 상태에 넣는 길. 통합 ③ 뒤 `Interface` 시험의 건너뜀이 풀리는지 확인할 것.
- `stage1.evaluate`에서 판정에 영향 없는 안내 줄은 `remarks`에 넣을 것 (`notes`가 비어 있지 않으면 NO-GO로 판정됨).
- `runtime-smoke.yml`의 DIDM unittest 줄에는 새 시험 모듈을 이 세션이 직접 더함 (메인 지시 2026-12-01, 중복 없이). 준법 기준선은 여전히 메인.
- **경로 B에서 드러난 것 (`E2E_V0.md` 2.2절):** 공시는 접수번호를 원출처로 써야 함 (서식 제목이 겹침, `pipeline.run`은 글의 `origin_id`를 읽음); 정정공시가 충격을 한 번 더 냄 (규칙 미정); 과거 공시의 `available_at` → `received_at` 변환은 아직 없음. 실행기는 이제 요청 규칙을 거침 (`Stages.rejected_requests`).
- 시도 2회 격자는 초안뿐 (`STAGE0_ATTEMPT2_GRID_DRAFT.md`): 소유자 답 → 초안 수정 → 격자·관문·규칙을 먼저 커밋 → 실행 → `ATTEMPTS` 한 줄. 그 전에는 돌리지 않음.
- 메인이 지금은 하지 말라고 한 것 (2026-12-01): 판단 v1 검증기 (승인 전), 유형 확률을 쓰는 사건 키 탐색 (Stage 1 뒤).
- **달력 범위 (2026-12-01):** 서명된 휴장표는 NYSE 2025~2027, KRX 2026~2027뿐. Stage 2 구간 (2015~2024)은 결정 달력이 거부함 → 그 구간 휴장표의 확보·소유자 서명이 먼저 (메인에 보고함, 이 세션 칸 아님). 결정 = 세션 시가, 기본 규칙은 "+1 거래일" (`DECISION_CALENDAR_V0.md`).
- 이 컨테이너에는 scipy가 없고 설치 명령은 권한 분류기가 막음 (다시 시도하지 말 것). `core.calendars`의 시각은 시험에서 `CalendarSet(config=<rules_v2.0.0.json의 calendars 블록>)`로 읽음.
- `confirm_repository_trust`는 부르지 않음 (메인 알림 2026-11-24: 부르면 세션이 신뢰 기기 전용이 되어 메인이 닿지 못함).
- 이 컨테이너에는 scipy·matplotlib이 없음. DIDM 코드는 numpy와 표준 라이브러리만 씀.
- 미검증: 호스트 CI, Python 3.13 이외 판에서의 Stage 0 숫자 일치.

### 대기 이유 (2026-12-01, 메인 정리)

| 기다리는 것 | 누가 | 풀리면 할 일 |
|---|---|---|
| 제안서 질문 21문항의 답 (OA-56) | 소유자 | 승인 항목만 `PREREG_V0_1.md`로 옮김 → 시도 2회 격자 초안 수정·등록 커밋 → Stage 0 시도 2회 실행 |
| 라이선스 (FinBERT·LM 사전, OA-59) | 소유자 | DIDM-6 기준선 채점기 래퍼 |
| Stage 1 준비 (주석자·표시 도구·본문 권리, OA-61) | 소유자 | 시범 표시 50건 → 정답 집합 → Stage 1 |
| 과거 휴장표: 미국 2015~2024, 한국 2015~2025 (DS-16: DATA_SOURCE가 서명 전 후보 파일 → 소유자 서명) | DATA_SOURCE, 소유자 | 실제 과거 공시의 결정 시각 (그 전에는 결정 달력이 범위 밖을 거부) |
| 통합 ③ (메인이 병합) | 메인 | 충돌·시험 문제가 나오면 메인이 연락. `tests.didm_filing_replay_acceptance`의 건너뛴 시험 1개가 켜지는지 확인 |

원장: DIDM-S2/d 행에 3e684e1·69db33b 두 커밋 (질문 21 포함), 메인이 통합 ③ 병합 때 적음.

## 4. 이어받는 법

```
git clone --no-checkout <origin> w && cd w
git sparse-checkout set --no-cone '/*' '!/docs/asset_expansion/cache/'
git checkout claude/didm-dev-20261124 && test ! -e docs/asset_expansion/cache
python -B -m unittest tests.didm_contract_acceptance tests.didm_schema_acceptance tests.didm_novelty_acceptance
```

하지 말 것: 보호 캐시·`.env` 열기, 유료·모델·공급사 호출, 모델 내려받기, 실제 가격으로 Stage 0, `PREREG_V0.md`와 등록 임계값 변경, `jsonschema`·`pydantic` 추가.
