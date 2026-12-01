# H2 판독 산출물 main 커밋 실행표 (⑧-1/c, 2026-12-01판)

- 대상: 소유자. 모든 명령은 소유자 PC의 Windows PowerShell 일반 창(관리자 권한 아님)에서 소유자가 실행합니다.
- 작성: 2026-12-01, Claude(로드맵 ⑧-1/c, `docs/nautilus_bridge/REMAINING_WORK_2026-11-24.md` 2.6절). 기준은 main `4054db4`(2026-11-29)입니다. `파일:줄`은 이 커밋의 줄입니다.
- **이 표는 2026-11-05 초안을 오늘의 저장소에 맞춰 다시 확인한 것입니다.** 초안은 브랜치 `claude/h2-readout-prep-20261104`의 `docs/nautilus_bridge/H2_MAIN_COMMIT_SHEET_DRAFT_2026-11-05.md`(커밋 `a76af7d`, "unreviewed draft")입니다. 초안의 사실과 결정은 그대로 두고, 바뀐 전제만 고쳤습니다. 전제마다 확인한 결과는 2절에 있습니다.
- **Claude는 산출물을 커밋하지 않습니다.** 소유자가 커밋하고 push하고 PR을 엽니다. 병합은 main 세션이 CI 통과 뒤에 합니다(1절).
- 판독 사실(원장 ⑧-1/b, main 세션이 전한 내용): 2026-11-05 소유자 PC에서 판독이 끝났고 유효합니다. 두 프로필 모두 최종 판정(final), 10세션 2026-10-21..2026-11-03, 스냅샷 `holdout_5m_60d_20261105`. 짧은 기록 파일의 판정 줄은 `verdict.json`에서 다시 만든 것입니다. 초안이 적은 나머지 사실(yfinance 1.4.1, 2026-11-05 06:45:16Z..06:55:54Z, 태그 클론, 비공개 사본의 `H2_READOUT_RECORD.txt`)은 초안에서 그대로 옮겼습니다.
- 경로 표기: 사용자 폴더 이름은 적지 않습니다. 명령은 `$env:USERPROFILE`을 쓰고, 글에서는 `C:\Users\<사용자>`로 적습니다. 결정 원문을 옮길 때도 같은 자리를 `<사용자>`로 줄였습니다(2026-11-11 이후 소유자 실행표와 `OWNER_RULINGS_LOG.md` 2026-11-19 절의 관례). 폴더 자리는 초안과 같습니다.
  - 태그 클론 `C:\Users\<사용자>\QUANTGEN-studies`(H-D3), 비공개 사본 `C:\Users\<사용자>\QUANTGEN-h2-private`, 판독 venv `C:\Users\<사용자>\QUANTGEN-h2venv`, 새 main 클론 `C:\Users\<사용자>\QUANTGEN-h2-main`, 도구 폴더 `C:\Users\<사용자>\QUANTGEN-h2-tools`.
- 절 번호: 초안 2~3절은 이 표의 3~4절, 초안 4~22절은 이 표의 6~24절입니다. 2절(전제 재확인)과 5절(Step 0)은 새로 넣었습니다. "실행표 11.1"은 판독 실행표(`H2_RUN_SHEET_2026-11-04.md`, 같은 초안 브랜치) 11.1절의 해시 14줄입니다.
- Claude가 이 표를 쓰며 한 것과 하지 않은 것은 26절에 있습니다. 요지: `paper_live/out*/` 안을 열거나 목록을 보지 않았고, 데이터 공급사나 GitHub에 접속하지 않았습니다.
- 이 표가 스스로 정할 수 없는 것은 25절 "확인 필요"에 모았습니다. 걸린 곳에 `[확인 필요 #n]`을 붙였고, 명령은 권고대로 적었습니다.

## 0. 한눈에 보기

| 항목 | 내용 |
|---|---|
| 누가 | 소유자가 커밋하고 push하고 PR을 엽니다. **병합은 main 세션(Claude)이 CI 통과 뒤에 합니다**("CI 통과 시 Claude 병합", `OWNER_RULINGS_LOG.md:553`, U4-나 절 `:728`). 소유자는 병합 버튼을 누르지 않습니다 |
| 어디서 | **새 클론 `C:\Users\<사용자>\QUANTGEN-h2-main`**(GitHub `main`, OneDrive 밖). H-D5 "별도 클론에서 PR"을 따릅니다. 메인 클론 `C:\Users\<사용자>\OneDrive\Desktop\QUANTGEN`은 쓰지 않고, 태그 클론 `C:\Users\<사용자>\QUANTGEN-studies`는 읽기만 합니다 |
| 무엇을 | 13개 파일. `replay_holdout/` 8개와 `verdict.json` 2개는 바이트 그대로 복사, `MANIFEST.json` 2개는 스냅샷 행 하나씩 추가, 짧은 기록 파일 1개 |
| 넣지 않는 것 | 스냅샷 `holdout_5m_60d_20261105.csv.gz` 2개(H-D6), 기록(transcript) 원본 `h2_readout_transcript_*.txt`(H-D11), `out*/`의 다른 파일 |
| 브랜치 | `owner/h2-readout-outputs-20261105` `[확인 필요 #2]` |
| 언제 | 막는 전제가 없습니다. main 동결은 2026-11-04에 풀렸고(U4-나), H-D5가 묶던 기간(7A.5~Step 10 병합)은 2026-11-19 Step 10 병합으로 끝났습니다(2절 P-03). 날짜는 소유자가 정합니다 `[확인 필요 #13]`. 이 표는 `paper_live`를 실행하지 않고 `~\.nextgen`도 열지 않으므로 다른 일과 겹쳐도 됩니다 |
| 시작 전에 | 2026-12-05 09:00 KST 1회 알림 `h2-readout-deadline-warning`이 H-D9대로 꺼졌는지 봅니다(5.2) `[확인 필요 #14]` |
| 공개 시점 | **push하는 순간 결과가 공개됩니다.** 저장소는 공개 유지입니다(GH-1 답, `OWNER_RULINGS_LOG.md:2009-2033`). 이 표는 H-D7의 "결과는 main 커밋 때 공개"를 이 push로 읽습니다. push 전에는 결과 수치를 Claude에게 보내지 않습니다 |
| 도구 | git과 Python(표준 라이브러리만). 스크립트 두 개를 도구 폴더에 만듭니다(10절). 저장소에는 이 일을 하는 도구가 없습니다(2절 P-19). 두 스크립트의 출력에는 결과 수치가 없어 Claude에게 보내도 됩니다 |
| 준법 기준선 | **고치지 않습니다.** 준법 점검은 `paper_live/`를 건너뛰므로 이 PR은 기준선(`docs/compliance/source-review.json`)을 바꿀 필요가 없습니다(2절 P-17). 기준선은 main 세션이 묶음마다 한 번 고칩니다 |
| 걸리는 시간 | 30~60분으로 추정합니다(클론 시간에 따라, 미검증) |

## 1. 이 표가 따르는 결정

### 1.1 원문

출처: main `docs/nautilus_bridge/OWNER_RULINGS_LOG.md`, "2026-11-04, Claude Code 채팅 (Step 7A 세션): 소유자 결정표 2차 답 (원문)" 절(`:771-837`). 초안은 같은 절을 커밋 `b099ae1`로 인용했습니다.

- `H-D3 = (가) C:\Users\<사용자>\QUANTGEN-studies (OneDrive 밖) [권고]`
- `H-D5 = (가) 동결 해제 뒤 별도 클론에서 PR. 7A.5부터 Step 10 병합까지는 main을 연구 브랜치에 합치지 않음 [권고]`
- `H-D6 = (가) 스냅샷은 비공개 보관, sha256·행 수 등 MANIFEST만 커밋 [권고]`
- `H-D7 = (가) 유효성 항목만. 결과는 main 커밋 때 공개 [권고]`
- `H-D9 = (가) 판독이 끝나면 끄고, 늦어지면 11-25 알림을 하나 더 둠 [권고]`
- `H-D11 = (가) 짧은 기록 파일을 새로 만듦(판정 줄, yfinance 버전, 시작·끝 시각; 컴퓨터 이름 제외) [권고]`
- `H-D13 = (가) 공개 기록으로 남기고, Claude 세션의 guard 스위트 실행은 계속 허용 [권고]`
- 먼저 정해진 결정: `U4 = (나) main 병합 동결을 지금 해제합니다.` (같은 파일 "main 병합 동결 해제 (U4-나)" 절, `:689-731`)
- PR 병합 방식: `"CI 통과 시 Claude 병합 (Recommended)"` (`:553`). U4-나 절이 동결 뒤 다시 적용했습니다(`:728`).

### 1.2 이 표의 읽기

| 결정 | 이 표가 하는 일 |
|---|---|
| H-D5 "별도 클론" | GitHub `main`에서 **새로** 복제한 세 번째 폴더. 메인 클론과 태그 클론은 커밋에 쓰지 않습니다(준비 문서 6.7 (가)). 메인 클론이 이제 연구 브랜치에 있지 않아도(2절 P-04) 결정 문구대로 별도 클론을 씁니다 |
| H-D5 뒷부분 | "7A.5부터 Step 10 병합까지"의 기간은 2026-11-19 Step 10 병합(main `6e077dc`)으로 끝났습니다. 그래서 이 표에는 연구 브랜치에 관한 단계가 없습니다. 결정을 바꾼 것이 아니라 기간이 지난 것입니다 |
| H-D6 "MANIFEST만" | 판독이 쓴 `holdout_5m_60d_20261105` 행 하나를 엔진이 쓴 필드 그대로 넣습니다(sha256, rows, first, last, tickers, saved_utc 등). `.csv.gz`는 넣지 않습니다 |
| H-D7 | push가 공개 시점입니다. 그 전에는 판정 줄, 평균, p, 날짜별 손익을 Claude에게 보내지 않습니다 |
| H-D9 | 판독은 11-05에 끝났으므로 12-05 알림은 꺼져 있어야 합니다. 꺼졌는지만 봅니다(5.2) |
| H-D11 | 비공개 사본의 `H2_READOUT_RECORD.txt`를 바이트 그대로, 이름만 바꿔 넣습니다(3.1) |
| H-D13 | 커밋 메시지와 PR 본문의 공개 기록 1번 |
| 준비 문서 6.7 | 대상은 `out*/replay_holdout`, `verdict.json`, 판독 기록입니다(분리 스펙 `docs/superpowers/specs/2026-10-23-quantgen-split-and-paper-pipeline-design.md:99-101` "Their outputs are copied into the main line and committed as artifacts"). 그래서 `summary.json`(재생 요약)과 `verdict.json`도 넣습니다 |

## 2. 전제 재확인 (11-05 초안 → 2026-12-01)

- 상태: **그대로**(오늘도 맞음), **바뀜**(새 사실을 적음), **미검증**(Claude가 확인할 수 없음, 소유자 화면의 점검이나 25절의 확인 필요 항목이 가림). 전제마다 이 셋 가운데 하나만 칸 맨 앞에 적습니다. 전제의 한 부분만 확인하지 못했으면 칸 안에 그 부분을 **미검증**으로 따로 적습니다.
- 근거의 `파일:줄`은 main `4054db4`입니다. "11-04와 같음"은 초안 브랜치의 기준 main `bb35b3b`와 파일 sha256이 같다는 뜻입니다.

### 2.1 결정과 일정

| # | 초안의 전제 | 오늘 | 근거 |
|---|---|---|---|
| P-01 | main 병합 동결은 풀렸고 "CI 통과 시 Claude 병합"이 다시 적용됨 | **그대로.** 그 뒤에 동결이 한 번 더 있었습니다: Step 10 마감 때 "Claude가 알린 때부터 F21이 끝날 때까지 main에 다른 PR을 병합하지 않습니다"(OS 확장 계획 초안은 이 기간을 "P3 ~ F21 main 병합 동결"로 그림). 이 기간은 2026-11-19 F21(main `6e077dc` push)로 끝났습니다. 그 뒤로 지금 걸린 동결 기록은 찾지 못했습니다 | `OWNER_RULINGS_LOG.md:689-731`, `:553`. 뒤의 동결: `docs/product/PILOT_OWNER_RUN_2026-11-11.md:686`, `docs/platform/PLATFORM_EXPANSION_2026-11-17.md:47`, 끝: `OWNER_RULINGS_LOG.md:1870, 1877`. 찾은 범위: `OWNER_RULINGS_LOG.md` 1400행 뒤에서 "동결", "병합하지 않"(없음), `docs/` 전체에서 "병합 동결", "main 동결", "merge freeze"(위의 두 동결과 그 해제 기록만 나옴), `REMAINING_WORK_2026-11-24.md`에서 "동결", "freeze"(동결 하네스 이야기뿐) |
| P-02 | H-D3·H-D5·H-D6·H-D7·H-D9·H-D11·H-D13 원문 | **그대로.** 출처 표기만 바뀜(초안 `b099ae1` → main `:771-837`) | `OWNER_RULINGS_LOG.md:780-788` |
| P-03 | H-D5 뒷부분: 이 PR이 병합된 뒤에도 Step 10 병합까지 main을 연구 브랜치에 합치지 않음. 병합 뒤 연구 브랜치 세션에 알림 | **바뀜.** Step 10 병합이 2026-11-19 01:20:38 KST main `6e077dc`("Merge branch 'claude/amazing-gauss-tdiguu'", 부모 `8e026ab`, `13f4dea`, `--no-ff --no-edit`)로 끝났습니다. 묶던 기간이 지났으므로 초안 19절 알림 글의 H-D5 줄과 20절의 연구 브랜치 세션 알림은 뺐습니다(21, 22절). PR 본문의 H-D5 줄은 빼지 않고, 그 기간이 11-19에 끝났다는 문장으로 바꿨습니다(18.2 "병합") | `OWNER_RULINGS_LOG.md:1876-1877` |
| P-04 | 메인 클론 `C:\Users\<사용자>\OneDrive\Desktop\QUANTGEN`은 연구 브랜치(`8a8c247` 이후)에 있음 | **바뀜.** 2026-11-19 F16에서 `git switch main`, F22까지 끝났다는 소유자 보고가 있습니다. 지금 어느 브랜치인지는 **미검증**. 이 표는 그 폴더를 쓰지 않으므로 확인하지 않아도 됩니다 | `docs/product/PILOT_OWNER_RUN_2026-11-11.md:849-912`, `OWNER_RULINGS_LOG.md:1870` |
| P-05 | 공개 저장소라 push가 곧 공개(H-D7) | **그대로.** 소유자가 GH-1에서 공개 유지를 골랐고(2026-11-19), 11-24 기록도 "공개 상태"라고 적습니다 | `OWNER_RULINGS_LOG.md:2011-2013, 2032`, `:2177` |
| P-06 | ⑧-4(분리 스펙 Phase 2)가 이 커밋을 기다림 | **그대로.** 문서 기준입니다: ⑧-4의 선행 조건은 ⑧-1이고, 분리 스펙은 두 프로필의 유효한 판독과 "archived evidence"를 요구합니다. 최신 로드맵 `REMAINING_WORK_2026-11-24.md`는 새 ID만 적어 ⑧-4 행이 없습니다. 원장에서 ⑧-4의 상태는 **미검증** | `REMAINING_WORK_2026-10-27.md:136`, 분리 스펙 `:369-373` |
| P-07 | 판독 사실(두 프로필 final, 10세션, 스냅샷 이름, 판정 줄은 `verdict.json`에서 다시 만듦) | **그대로.** 원장 ⑧-1/b와 같습니다. yfinance 1.4.1과 시작·끝 시각은 초안에서 옮겼고 원장 문구와 대조하지 않았습니다(**미검증**) | 원장 ⑧-1/b(main 세션 전달), 초안 머리말 |
| P-08 | 원장 ⑧-1/b: "main 커밋은 소유자 결정 H-D5를 기다림" | **미검증.** 원장 문구가 무엇을 기다린다는 뜻인지 Claude는 확인할 수 없습니다. 확인한 사실: H-D5는 2026-11-04에 (가)로 답이 있고, 동결도 같은 날 풀렸고, H-D5가 묶던 기간도 11-19에 끝났습니다(P-03). 이 표는 남은 소유자 결정이 없다고 읽습니다 | `OWNER_RULINGS_LOG.md:689-731, 780-788`, `[확인 필요 #13]` |

### 2.2 코드, 형식, git

| # | 초안의 전제 | 오늘 | 근거 |
|---|---|---|---|
| P-09 | `MANIFEST.json` 형식: 스냅샷 이름이 키인 객체, `json.dumps(indent=1, default=str)`, 끝 줄바꿈 없음, `Path.write_text`(Windows에서 CRLF), 새 행은 맨 끝, 완전한 pull만 저장 | **그대로.** `paper_live/engine.py`가 태그·11-04·오늘 모두 sha256 `642fc67b10399887…`로 같습니다 | `paper_live/engine.py:132-153`(쓰기 `:149`), `:181-185` |
| P-10 | `verdict.json`의 `frozen_file`은 판독 때의 절대 경로, 판정 줄 형식은 `verdict.py`의 print | **그대로.** `paper_live/verdict.py` sha256 `769ab357be740a9e…`(태그와 같음) | `paper_live/verdict.py:172, 174, 179-181` |
| P-11 | 완전한 pull의 종목: base 27개, krx 21개. 스크립트의 `PROFILES` 목록 | **그대로.** main의 `paper_live/config.py`(태그와 sha256 같음)로 두 프로필의 `UNIVERSE`+`INVERSE_ETFS`를 계산했고 스크립트 목록과 글자까지 같습니다 | `paper_live/config.py:44, 73, 228-258`, `paper_live/engine.py:49-50` |
| P-12 | `.gitattributes`가 `# Byte-exact: ...`와 `* -text` 두 줄 | **그대로.** 파일이 11-04와 같습니다 | `.gitattributes:1-2` |
| P-13 | 태그 `studies-of-record-2026-10-23` = 태그 객체 `6e7c1f7…`, 커밋 `eacd57d…` | **그대로.** Claude 클론에서 `git rev-parse`로 확인했습니다 | `tests/frozen_guard.py:31-32` |
| P-14 | 태그 커밋이 main의 조상 | **미검증.** Claude의 클론은 얕은 클론이라 git으로 확인하지 못했습니다(`git merge-base --is-ancestor eacd57d… 4054db4`가 1로 끝남, 역사가 baseline까지 닿지 않음). 문서 근거는 있습니다: README가 `eacd57d`를 main의 baseline이라고 적고, 10-27 안내서에는 그날 Claude가 같은 점검(`origin/main` 기준)을 돌려 "참"을 얻었다고 적혀 있습니다. 오늘의 main으로 다시 돌린 것은 아닙니다. 8.2의 점검이 소유자 화면에서 확인합니다 | `README.md:79-82`, `OWNER_GUIDE_1-3_1-5_2026-10-27.md:34` |
| P-15 | `tests/frozen_guard.py:55-63`의 대기 목록이 작업 트리의 `out*/verdict.json` H2 상태를 봄. 병합 뒤 H2 두 줄이 빠지고 GROKTEAM look 때문에 조항 (d)는 남음 | **그대로.** 파일이 11-04와 같습니다 | `tests/frozen_guard.py:55-63, 85-91` |
| P-16 | 신원 비교에 쓰는 소유자 커밋 `563db54`(7A.3 기록) | **바뀜.** 좋은 쪽으로 바뀌었습니다. 11-05에는 연구 브랜치에만 있었으나 Step 10 병합으로 main 역사 안에 있습니다. 새 main 클론에서 바로 읽힙니다 | `git merge-base --is-ancestor 563db54 origin/main` 참 |
| P-17 | 준법 점검이 `paper_live/`를 보관 폴더로 건너뜀. 그래서 이 PR에 기준선 단계가 없음 | **그대로.** `tools/compliance/check.py`가 11-04와 같습니다. 오늘 main에서 `python -m tools.compliance.check --check`가 `consistency_status: PASS`였습니다 | `tools/compliance/check.py:34, 93-98, 135-136` |
| P-18 | main 끝 커밋(초안이 11-05에 읽은 `a41fd7a`) | **바뀜.** 오늘 `4054db48d4cb0dea01a431f4db3eb41e73e954b0`(2026-11-29). 소유자가 복제할 때는 더 뒤일 수 있습니다. 스크립트는 "HEAD = origin/main"만 봅니다 | `git rev-parse origin/main` |
| P-19 | `MANIFEST.json` 합치기와 기록 점검은 표 안의 스크립트 두 개로 함 | **그대로.** 저장소에는 이 일을 하는 도구가 없습니다(main에서 `h2_manifest_merge`, `h2_record_check`, `H2_READOUT_RECORD`를 찾아 없음). 10절의 스크립트는 초안과 글자까지 같고, 10.3의 점검 해시를 다시 계산해 같았습니다 | 26절 |
| P-20 | main에 `out*/data/MANIFEST.json`과 `replay_holdout/`이 이미 있는지 | **미검증.** Claude는 어느 ref에서도 `paper_live/out*/` 안을 보지 않았습니다. 12.1의 스크립트와 15절의 목록이 소유자 화면에서 가립니다 | — |

### 2.3 CI, 명령, 소유자 PC

| # | 초안의 전제 | 오늘 | 근거 |
|---|---|---|---|
| P-21 | 워크플로는 두 개이고, 둘 다 sparse checkout이 `paper_live/`를 뺌 | **바뀜.** 지금 네 개입니다. 이 PR(`paper_live/` 아래만 바꿈)에서 도는 것은 `Compliance document review / Document and source consistency` 하나입니다. 그 checkout은 `!/paper_live/`로 이 파일들을 받지 않습니다 | 아래 표 |
| P-22 | `Runtime packaging smoke`의 경로 필터가 `.github/workflows/runtime-smoke.yml:6` | **바뀜.** 필터는 지금 `:9`에 있고, 여전히 `paper_live/`가 없습니다 | `.github/workflows/runtime-smoke.yml:8-9` |
| P-23 | `git switch`(git 2.23 이상) | **바뀜.** 소유자 PC에서 확인됐습니다. 소유자가 2026-11-19 F16에서 `git switch main`을 썼고 F22까지 끝냈습니다 | `PILOT_OWNER_RUN_2026-11-11.md:849-855` |
| P-24 | GitHub 로그인 필요 여부, push 가능 여부 | **바뀜.** push는 확인됐습니다: 소유자 PC에서 GitHub main에 push했습니다(F21, 2026-11-19). 새 클론에서 로그인 창이 뜨는지는 **미검증** | `OWNER_RULINGS_LOG.md:1866-1877` |
| P-25 | Windows PowerShell 5.1 | **그대로.** 소유자 실행표들은 "Windows PowerShell" 일반 창을 쓰고, 소유자는 그 창으로 11-19 F22까지 마쳤습니다. 이 표의 명령은 5.1에서 쓰는 문법만 씁니다 | `PILOT_OWNER_RUN_2026-11-11.md:89` |
| P-26 | 판독 venv `QUANTGEN-h2venv`(실행표 15절 3번: main 커밋까지 두자는 제안) | **미검증.** 없으면 전역 `python`을 씁니다. 두 스크립트는 표준 라이브러리만 씁니다 | 6.3 |
| P-27 | 사용자 폴더 이름을 명령에 그대로 적음 | **바뀜.** 표기만 바뀌었습니다: `$env:USERPROFILE`로 적습니다. 폴더 자리는 같습니다. 5.1이 같은 자리인지 확인합니다 | 머리말 |
| P-28 | `frozen_file`의 사용자 폴더 이름은 main 문서에 이미 공개돼 있음 | **그대로.** `docs/ARCHITECTURE_REVIEW.md:4`에 여전히 사용자 폴더 경로가 있습니다 | `[확인 필요 #6]` |
| P-29 | 12-05 09:00 KST 1회 알림 `h2-readout-deadline-warning`은 판독이 끝나면 끔(H-D9) | **미검증.** 껐다는 기록을 찾지 못했습니다. 오늘(12-01)부터 4일 뒤입니다. 켜져 있으면 잘못 울릴 수 있습니다(준비 문서 6.6) | 분리 스펙 `:633-635`, `[확인 필요 #14]` |
| P-30 | 5분봉 보관 기한(코드상 마지막 평일 12-11) | **바뀜.** 이 기한은 더는 걸리지 않습니다: 판독은 11-05에 끝났습니다. 다만 태그 클론과 비공개 사본이 유일한 원본입니다. H-D4로 다시 돌리지 않으므로 지우지 않습니다 | 준비 문서 2.3 |

P-21의 네 워크플로:

| 워크플로 | 이 PR에서 | 근거 |
|---|---|---|
| `compliance-review.yml` | 돎(모든 pull request). checkout이 `!/paper_live/`로 이 파일들을 받지 않습니다 | `.github/workflows/compliance-review.yml:3-10, 29-37` |
| `runtime-smoke.yml` | 돌지 않음. pull request 경로 필터에 `paper_live/`가 없습니다 | `.github/workflows/runtime-smoke.yml:8-9` |
| `nautilus-registration.yml` | 돌지 않음. 경로 필터가 `tools/nautilus/register_e1.py`, `docs/nautilus_bridge/*.md` 등뿐입니다 | `.github/workflows/nautilus-registration.yml:13-20` |
| `platform-build.yml` | 돌지 않음. 수동 실행과 `v*` 태그 push뿐입니다 | `.github/workflows/platform-build.yml:7-31` |

## 3. 넣는 파일

| # | 저장소 경로 | 출처 | 방법 | 기대 git 상태 |
|---|---|---|---|---|
| 1-4 | `paper_live/out/replay_holdout/days.csv`, `fills.jsonl`, `summary.json`, `trades.jsonl` | 태그 클론의 같은 경로 | 바이트 그대로 복사. sha256 = 실행표 11.1 | `??`(새 파일) |
| 5-8 | `paper_live/out_krx/replay_holdout/` 같은 4개 | 같음 | 같음 | `??` |
| 9 | `paper_live/out/verdict.json` | 같음 | 같음 | ` M`(10-23의 main에서 두 `verdict.json`은 pending이었음, 분리 스펙 `:373`) |
| 10 | `paper_live/out_krx/verdict.json` | 같음 | 같음 | ` M` |
| 11 | `paper_live/out/data/MANIFEST.json` | main의 파일 + 판독이 쓴 행 | 스크립트로 행 하나 추가(3.2) | ` M`. main에 파일이 없으면 `??` |
| 12 | `paper_live/out_krx/data/MANIFEST.json` | 같음 | 같음 | 같음 |
| 13 | `paper_live/H2_READOUT_RECORD_2026-11-05.txt` | `C:\Users\<사용자>\QUANTGEN-h2-private\H2_READOUT_RECORD.txt` | 바이트 그대로 복사 | `??` |

### 3.1 짧은 기록 파일의 위치 (제안) `[확인 필요 #1]`

제안: `paper_live/H2_READOUT_RECORD_2026-11-05.txt`.

- 판독 산출물 옆에 둡니다. 분리 스펙은 판독 기록("the readouts")을 `out*/replay_holdout`, `verdict.json`과 함께 main에 넣는 산출물로 적습니다(`:99-101`).
- `out/`이나 `out_krx/` 한쪽에 넣지 않습니다. 한 파일이 두 프로필을 다룹니다.
- `out*/` 밖에 둡니다. Claude 세션들은 `paper_live/out*/` 안을 읽지 않는 규칙으로 일해 왔습니다. 공개 뒤 ⑧-4 스펙이 이 기록을 인용할 때 그 규칙과 부딪히지 않습니다. `tests/frozen_guard.py`도 이 파일을 보지 않습니다.
- CI는 이 파일을 읽지 않습니다. 이 PR에서 도는 유일한 워크플로의 checkout이 `paper_live/`를 빼고(2절 P-21), 준법 점검은 `paper_live`를 보관 폴더로 건너뜁니다(P-17).
- 이름에 날짜를 붙여 나중의 GROKTEAM 판독 기록과 구별합니다. 내용은 바꾸지 않으므로 비공개 사본과 sha256이 같습니다.
- 다른 안: `docs/nautilus_bridge/H2_READOUT_RECORD_2026-11-05.txt`(⑧ 로드맵 문서 옆). 이 경우 13.1, 13.2, 15, 16절의 경로와 커밋 메시지, PR 본문의 경로를 바꿉니다.

### 3.2 `MANIFEST.json` 행 합치기 설계 (코드에서)

- 형식(`paper_live/engine.py:137-153`, `save_bars`, 태그와 같은 파일):
  - 파일은 스냅샷 이름을 키로 하는 JSON 객체 하나입니다. 행 필드는 `file`, `sha256`(`.csv.gz`의 sha256, 소문자), `tickers`(정렬), `rows`, `first`, `last`, `saved_utc`, `source`, `interval`, `period`, `start`, `end` 순서입니다.
  - 새 스냅샷은 기존 파일을 읽어 키 하나를 맨 끝에 더한 뒤 `json.dumps(man, indent=1, default=str)`로 통째로 다시 씁니다(`:149`). 끝 줄바꿈은 없습니다.
  - `Path.write_text`로 쓰므로 Windows에서는 줄바꿈이 CRLF입니다. 저장소의 `.gitattributes`가 `* -text`라 git은 바이트를 바꾸지 않습니다.
  - 스냅샷은 모든 종목을 받았을 때만 저장됩니다(`engine.py:181-182`). 그래서 행의 `tickers`는 base 27개, krx 21개 전부여야 합니다(`config.py`의 `UNIVERSE` + `INVERSE_ETFS`, 2절 P-11).
- 왜 태그 클론의 `MANIFEST.json`을 통째로 복사하지 않나: 판독이 쓴 파일은 "태그의 행 + 새 행"입니다. 태그 뒤 main에 다른 행이 더해졌다면 통째 복사는 그 행을 지웁니다. 그래서 **main의 파일에 그 행 하나만 더합니다.** main의 행이 태그와 같고 줄바꿈도 같으면 결과는 판독이 쓴 파일과 바이트까지 같아집니다(실행표 11.1 해시와 일치).
- 스크립트 `h2_manifest_merge.py`가 하는 점검(하나라도 어긋나면 `STOP`, 아무것도 쓰지 않음):
  1. 실행표 11.1 해시 목록이 기대한 14개 경로를 담고, 태그 클론 HEAD가 `eacd57d…`이고, 태그 클론의 14개 파일이 그 해시와 같습니다.
  2. main 클론이 `main`이 아닌 새 브랜치에 있고 HEAD가 `origin/main`과 같습니다(커밋 전).
  3. 판독의 `MANIFEST.json`이 엔진 형식 그대로이고, 새 행이 맨 끝에 있고, 그 행이 판독이 쓰는 모양(파일 이름, 종목 전부, yfinance, 5m, 60d, 저장 날짜 2026-11-05)이며, 행의 sha256이 실행표 11.1의 `.csv.gz` 해시와 같습니다.
  4. 판독이 태그의 다른 행을 하나도 바꾸지 않았습니다(태그 커밋의 파일과 비교).
  5. main HEAD의 `MANIFEST.json`이 엔진 형식이고 그 행이 아직 없습니다. 합친 뒤 main의 행은 그대로이고 순서도 같으며, 새 행은 맨 끝에 있고 판독의 행과 같습니다.
  6. 차이의 모양이 "행 하나 추가"뿐입니다(지운 줄 0개, 더한 줄 base 42개, krx 36개).
- 순서: dry run(아무것도 쓰지 않음, 차이를 화면에 보임) → 소유자가 차이를 봄 → `--write`. `--write`도 같은 점검을 처음부터 다시 하고, 모두 통과할 때만 씁니다. 같은 내용이 이미 써져 있으면 다시 쓰지 않습니다.
- 경우별 동작:

| main의 상태 | 스크립트 | 결과 |
|---|---|---|
| main 파일 = 태그 파일 | 행 추가 | 판독 파일과 바이트까지 같음. 14절에서 `OK` |
| main에 태그 뒤 행이 더 있거나 줄바꿈이 다름 | 행 추가, main의 줄바꿈 유지 | 바이트는 다름. 14절에서 `MERGED`(정상) |
| main과 태그 모두 파일을 추적하지 않음 | 판독 파일을 그대로 씀(그 행만 들어 있음) | 새 파일 `??`. 더한 줄 base 44개, krx 38개 |
| main에 이미 그 행이 있음 / main 파일이 엔진 형식이 아님 / 태그는 추적하는데 main에 없음 | `STOP` | 멈추고 보고. Claude가 다른 방법을 설계합니다 |

- 2026-12-01 Claude가 가짜 자료로 만든 스크래치 저장소에서 위 표의 첫 두 줄과 "main이 LF" 경우를 돌려 보았습니다(26절). 셋째 줄(둘 다 추적하지 않음)은 돌리지 않았습니다.

### 3.3 `verdict.json`의 `frozen_file` `[확인 필요 #6]`

- `verdict.json`에는 `frozen_file` 필드가 있고, 값은 판독 때의 절대 경로입니다(`paper_live/verdict.py:172`, `str(E.OUT / FROZEN_FILE)`). 즉 `C:\Users\<사용자>\QUANTGEN-studies\paper_live\out\HYPOTHESES_frozen.json` 꼴로 Windows 사용자 폴더 이름이 들어 있습니다. 컴퓨터 이름은 없습니다.
- 이 표는 바이트 그대로 넣습니다. 바이트 대조(실행표 11.1)가 증거이기 때문입니다. 같은 사용자 폴더 이름은 main 문서에 이미 공개돼 있습니다(예: `docs/ARCHITECTURE_REVIEW.md:4`).

## 4. 멈춤 규칙 (시작 전에 읽기)

- 멈추면 그 단계의 출력에서 기대와 다른 줄 원문만 main 세션(Claude)에게 보냅니다. push 전에는 판정 줄, 평균, p, 날짜별 손익을 넣지 않습니다(H-D7). 두 스크립트의 출력은 그대로 보내도 됩니다.
- 멈춘 뒤 혼자 고치지 않습니다. 파일을 손으로 고치거나, 지우거나, `git reset`·`git checkout`·`git clean`으로 되돌리지 않습니다. push 전이면 아무것도 공개되지 않았습니다.

| 단계 | 신호 | 할 일 |
|---|---|---|
| 어디서든 | 기대와 다른 출력, `Traceback`, `fatal:`, `error:` | 멈춤. 그 줄을 보냄 |
| 5.1 | 태그 클론이나 비공개 기록 파일이 `False`, 도구 폴더나 새 main 폴더가 `True` | 멈춤. 지우거나 덮어쓰지 않음 |
| 6.2, 7 | `paths:`가 14가 아님, `DIFF`, `MISSING` | 멈춤. 태그 클론과 비공개 사본의 파일을 고치지 않음 |
| 7 | 태그 클론 HEAD가 `eacd57d…`가 아님, `git status`에 `paper_live/out/`·`paper_live/out_krx/` 밖의 경로 | 멈춤 |
| 8.2 | 브랜치가 `main`이 아님, HEAD ≠ `origin/main`, 트리가 깨끗하지 않음, `* -text` 없음, 태그 커밋이 조상이 아님 | 멈춤 |
| 8.3 | git 신원이 비어 있지 않은데 `563db54`의 신원과 다름 | 멈춤. 어느 신원으로 커밋할지 정한 뒤 진행 |
| 9 | `git ls-remote`가 무엇이든 출력함 | 멈춤. 같은 이름의 브랜치가 GitHub에 이미 있음 |
| 10.3 | 해시 앞 16자리가 다름 | 그 블록을 다시 붙여 넣고 다시 확인. 두 번째도 다르면 멈춤 |
| 12.1, 12.3 | `RESULT: STOP`, `exit code: 1` | 멈춤. `STOP` 줄을 보냄. `--write`를 돌리지 않음. `MANIFEST.json`을 손으로 고치지 않음 |
| 12.2 | 차이에 `-` 줄이 있음, 새 행 밖의 `+` 줄이 있음 | 멈춤(스크립트가 먼저 `STOP`을 내야 하지만 눈으로도 봄) |
| 13.2 | `RESULT: STOP` | 멈춤. 기록 파일을 고치지 않음 |
| 14 | `DIFF`, `STOP` | 멈춤 |
| 15 | 13줄이 아님, `replay_holdout` 파일이 ` M` | 멈춤. ` M`은 main에 홀드아웃 재생 산출물이 이미 있었다는 뜻입니다. main은 판독을 돌리지 않습니다(분리 스펙 3.1 3번) |
| 16, 17.3 | 13개 밖의 경로, `.csv.gz` | 멈춤. `git add -A`나 `git add .`를 쓰지 않음 |
| 19 | `rejected`, `non-fast-forward`, 인증 실패 | 멈춤. `--force` 금지 |
| 20 | PR에 충돌 표시, 파일 수가 13이 아님, CI 실패 | PR을 고치지 않고 main 세션에 알림 |

## 5. Step 0. 시작 전 확인 (새로 넣은 절)

### 5.1 폴더 자리

```powershell
$U = $env:USERPROFILE; $U
Test-Path -LiteralPath "$U\QUANTGEN-studies" -PathType Container
Test-Path -LiteralPath "$U\QUANTGEN-h2-private\H2_READOUT_RECORD.txt"
Test-Path -LiteralPath "$U\QUANTGEN-h2-tools"
Test-Path -LiteralPath "$U\QUANTGEN-h2-main"
```

- 기대 5줄:
  1. `C:\Users\<사용자>`. H-D3의 태그 클론 `C:\Users\<사용자>\QUANTGEN-studies`가 있는 바로 그 사용자 폴더여야 합니다. 다르면 멈춥니다.
  2. `True`(태그 클론)
  3. `True`(비공개 사본의 짧은 기록 파일)
  4. `False`(도구 폴더가 아직 없음)
  5. `False`(새 main 클론이 아직 없음)
- 4, 5줄이 `True`이면 이전 시도의 폴더일 수 있습니다. 멈추고 보냅니다.

### 5.2 12-05 알림 (H-D9) `[확인 필요 #14]`

- Claude 데스크톱 앱의 예약 작업 목록에서 `h2-readout-deadline-warning`(2026-12-05 09:00 KST 1회)을 찾습니다(분리 스펙 `:633-635`).
- 없거나 꺼져 있으면 다음으로 갑니다.
- 켜져 있으면 끕니다. H-D9 "(가) 판독이 끝나면 끄고"를 그대로 하는 것이고 새 결정이 아닙니다. 판독은 11-05에 끝났습니다.
- 앱 화면에서 끄는 위치와, 이 알림이 어느 폴더의 `verdict.json`을 보는지는 미검증입니다(실행표 확인 필요 #7).

### 5.3 같이 해도 되는 것

- 이 표는 `paper_live`를 실행하지 않고 `~\.nextgen`을 열지 않습니다. 파일럿, 테스트 스위트, QUANTGEN 앱과 겹쳐도 됩니다(초안 0절과 같음).

## 6. Step 1. 준비

### 6.1 도구 폴더

```powershell
$U = $env:USERPROFILE; $tools = "$U\QUANTGEN-h2-tools"
New-Item -ItemType Directory -Path $tools | Out-Null
Test-Path -LiteralPath $tools -PathType Container
```

- 기대: `True`.
- 이 폴더는 저장소 밖입니다. 스크립트, 해시 목록, 커밋 메시지 파일만 둡니다.

### 6.2 실행표 11.1 해시 목록

실행표 11.1에서 보관한 14줄(`<해시 64자>  <상대 경로>`)을 도구 폴더의 `hashes_11_1.txt`로 저장합니다.

- 텍스트 파일로 보관했으면 그 파일을 이 이름으로 복사합니다(`Copy-Item <보관 파일> "$env:USERPROFILE\QUANTGEN-h2-tools\hashes_11_1.txt"`).
- 아니면 메모장으로 만듭니다. 아래 명령에서 "새 파일을 만드시겠습니까?"에 "예"를 누르고, 14줄을 붙여 넣고, 저장합니다(인코딩 "UTF-8").

```powershell
notepad "$env:USERPROFILE\QUANTGEN-h2-tools\hashes_11_1.txt"
```

- 기대: 메모장이 열립니다. 저장하고 닫습니다.

목록 점검:

```powershell
$U = $env:USERPROFILE; $tag = "$U\QUANTGEN-studies"; $tools = "$U\QUANTGEN-h2-tools"
$want = @{}
Get-Content -LiteralPath "$tools\hashes_11_1.txt" | ForEach-Object {
  if ($_ -match '^\s*([0-9A-Fa-f]{64})\s+(\S.*?)\s*$') {
    $rel = $matches[2]
    if ($rel.StartsWith("$tag\", [System.StringComparison]::OrdinalIgnoreCase)) { $rel = $rel.Substring($tag.Length + 1) }
    $want[$rel] = $matches[1].ToUpper()
  }
}
"paths: $($want.Count)"
$want.Keys | Sort-Object
```

- 기대: `paths: 14`, 그리고 아래 14개 경로(순서는 다를 수 있음).
  - `paper_live\out\replay_holdout\days.csv`, `fills.jsonl`, `summary.json`, `trades.jsonl`
  - `paper_live\out_krx\replay_holdout\days.csv`, `fills.jsonl`, `summary.json`, `trades.jsonl`
  - `paper_live\out\verdict.json`, `paper_live\out_krx\verdict.json`
  - `paper_live\out\data\MANIFEST.json`, `paper_live\out_krx\data\MANIFEST.json`
  - `paper_live\out\data\holdout_5m_60d_20261105.csv.gz`, `paper_live\out_krx\data\holdout_5m_60d_20261105.csv.gz`
- 경로가 `C:\Users\<사용자>\QUANTGEN-studies\`로 시작하는 줄(준비 문서 5.3 양식)도 받아들입니다. 경로 끝이 `...`로 잘린 줄이 있으면 멈춥니다.

### 6.3 Python

```powershell
$U = $env:USERPROFILE; $py = "$U\QUANTGEN-h2venv\Scripts\python.exe"; if (-not (Test-Path -LiteralPath $py)) { $py = (Get-Command python).Source }
$py
& $py -I -B -c "import sys; print(sys.version.split()[0])"
```

- 기대: 1줄은 `C:\Users\<사용자>\QUANTGEN-h2venv\Scripts\python.exe`(판독 venv). venv를 지웠으면 전역 Python 경로가 나옵니다(2절 P-26). 2줄은 `3.13.x`. `python`을 찾지 못한다는 오류가 나면 멈춥니다.
- 두 스크립트는 표준 라이브러리만 씁니다. 어느 쪽이든 됩니다. `-I`는 현재 폴더의 파일을 모듈로 읽지 않게 하고, `-B`는 `.pyc`를 쓰지 않게 합니다.
- 아래 블록마다 첫 줄에서 `$U`, `$py` 등을 다시 정합니다. 창을 새로 열어도 됩니다.

## 7. Step 2. 소스 점검 (태그 클론, 읽기만)

```powershell
Set-Location "$env:USERPROFILE\QUANTGEN-studies"
git rev-parse HEAD
git status --porcelain --untracked-files=all
```

- 기대 1줄: `eacd57d2b0821ad796ab9b66d2d2c96a3d71081f`.
- 그다음 줄들: 실행표 10.1과 같은 목록. 모든 경로가 `paper_live/out/` 또는 `paper_live/out_krx/`로 시작합니다. 판독 뒤 새 경로가 생겼으면 멈춥니다.

```powershell
$U = $env:USERPROFILE; $tag = "$U\QUANTGEN-studies"; $tools = "$U\QUANTGEN-h2-tools"; $private = "$U\QUANTGEN-h2-private"
$want = @{}
Get-Content -LiteralPath "$tools\hashes_11_1.txt" | ForEach-Object {
  if ($_ -match '^\s*([0-9A-Fa-f]{64})\s+(\S.*?)\s*$') {
    $rel = $matches[2]
    if ($rel.StartsWith("$tag\", [System.StringComparison]::OrdinalIgnoreCase)) { $rel = $rel.Substring($tag.Length + 1) }
    $want[$rel] = $matches[1].ToUpper()
  }
}
foreach ($rel in ($want.Keys | Sort-Object)) {
  $p = Join-Path $tag $rel
  if (-not (Test-Path -LiteralPath $p)) { "MISSING  $rel"; continue }
  $h = (Get-FileHash -Algorithm SHA256 -LiteralPath $p).Hash
  "{0}  {1}" -f $(if ($h -eq $want[$rel]) { "OK  " } else { "DIFF" }), $rel
}
Test-Path -LiteralPath "$private\H2_READOUT_RECORD.txt"
```

- 기대: `OK  `로 시작하는 14줄, 마지막 줄 `True`.
- 판독 뒤 산출물이 한 바이트도 바뀌지 않았다는 확인입니다. 12절의 스크립트도 같은 점검을 다시 합니다.

## 8. Step 3. 새 main 클론

### 8.1 폴더가 비어 있는지

```powershell
Test-Path -LiteralPath "$env:USERPROFILE\QUANTGEN-h2-main"
```

- 기대: `False`. `True`이면 멈춥니다.

### 8.2 GitHub `main`에서 복제

```powershell
Set-Location $env:USERPROFILE
git clone --branch main https://github.com/xkg4real/quantgen.git QUANTGEN-h2-main
```

- 기대: `Cloning into 'QUANTGEN-h2-main'...`, 진행 줄들(`Receiving objects: 100%`, `Resolving deltas: 100%`, `Updating files: 100%`). `detached HEAD` 안내는 나오지 않습니다.
- GitHub 로그인 창이 뜨면 평소 계정으로 로그인합니다(2절 P-24).
- `Filename too long`이나 네트워크 오류가 나면 멈춥니다. 반쯤 만들어진 폴더는 그대로 둡니다.

```powershell
Set-Location "$env:USERPROFILE\QUANTGEN-h2-main"
git rev-parse --abbrev-ref HEAD
git rev-parse HEAD origin/main
git status --porcelain
Test-Path .git -PathType Container
Get-Content .gitattributes
git merge-base --is-ancestor eacd57d2b0821ad796ab9b66d2d2c96a3d71081f HEAD; "tag commit is an ancestor: $($LASTEXITCODE -eq 0)"
git log -1 --format="%h %ci %s" HEAD
```

- 기대:
  1. `main`
  2. 같은 40자 해시 두 줄(그때의 main 끝. Claude가 2026-12-01에 읽은 끝은 `4054db48d4cb0dea01a431f4db3eb41e73e954b0`이고, 더 뒤의 커밋이어도 됩니다)
  3. 출력 없음
  4. `True`
  5. `# Byte-exact: frozen studies pin file sha256s, so never convert line endings.`와 `* -text`
  6. `tag commit is an ancestor: True`(2절 P-14)
  7. 한 줄. **앞의 짧은 해시를 적어 둡니다**(PR 본문의 "main 기준 커밋").

### 8.3 커밋 신원

```powershell
Set-Location "$env:USERPROFILE\QUANTGEN-h2-main"
git config user.name
git config user.email
git log -1 --format="%an <%ae>" 563db54
```

- 기대: 1, 2줄이 3줄의 이름, 이메일과 같습니다. 3줄은 소유자가 커밋한 7A.3 기록 커밋 `563db54`의 신원입니다. 이 커밋은 이제 main 역사 안에 있습니다(2절 P-16).
- 1, 2줄이 비어 있으면(전역 설정이 없으면) 아래로 **이 클론에만** 같은 신원을 설정하고 위 블록을 다시 돌립니다. 전역 설정은 바꾸지 않습니다.

```powershell
Set-Location "$env:USERPROFILE\QUANTGEN-h2-main"
git config user.name "$(git log -1 --format=%an 563db54)"
git config user.email "$(git log -1 --format=%ae 563db54)"
```

- 기대: 출력 없음.
- 비어 있지 않은데 다르면 멈춥니다.

## 9. Step 4. 작업 브랜치 `[확인 필요 #2]`

```powershell
Set-Location "$env:USERPROFILE\QUANTGEN-h2-main"
git ls-remote --heads origin owner/h2-readout-outputs-20261105
git switch -c owner/h2-readout-outputs-20261105
git rev-parse --abbrev-ref HEAD
```

- 기대: 1줄 명령은 출력 없음(GitHub에 같은 이름이 없음). `Switched to a new branch 'owner/h2-readout-outputs-20261105'`. 마지막 줄 `owner/h2-readout-outputs-20261105`.
- `git switch`는 소유자 PC에서 이미 썼습니다(2절 P-23). 그래도 모른다는 오류가 나면 같은 자리에서 `git checkout -b owner/h2-readout-outputs-20261105`를 씁니다.

## 10. Step 5. 스크립트 두 개 만들기

블록 하나를 통째로 복사해 붙여 넣습니다. `@'`부터 `'@`까지가 스크립트입니다. 마지막 `'@`는 줄의 맨 앞에 있어야 합니다. 붙여 넣는 동안 `>>`로 시작하는 줄이 이어지는 것은 정상입니다. 두 스크립트는 초안 8.1, 8.2와 글자까지 같습니다(2절 P-19).

### 10.1 `h2_manifest_merge.py` (MANIFEST 행 합치기)

```powershell
$code = @'
"""H2 main commit (H-D5, H-D6): add the holdout snapshot's row to main's paper_live/out*/data/MANIFEST.json.

Reads only, unless --write: the tag clone (its outputs and git objects), the 11.1 hash list and the new main
clone. With --write it writes only <main>/paper_live/out/data/MANIFEST.json and .../out_krx/data/MANIFEST.json.
The format is paper_live/engine.py save_bars(): json.dumps(manifest, indent=1, default=str), no final newline,
the platform's line breaks; a new snapshot is a new key appended last.
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

TAG_COMMIT = "eacd57d2b0821ad796ab9b66d2d2c96a3d71081f"
# every ticker of a complete pull, sorted as save_bars() stores them (the tag's config.py UNIVERSE + INVERSE_ETFS)
PROFILES = {
    "paper_live/out": ("AUDUSD=X AZN.L CL=F ES=F EURUSD=X GBPUSD=X GC=F GLD HSBA.L HYG IEF ISF.L IWM NQ=F PSQ QQQ "
                       "RTY=F RWM SH SHEL.L SPY TBF TLT USDJPY=X USO ZB=F ZN=F").split(),
    "paper_live/out_krx": ("000660.KS 005380.KS 005930.KS 069500.KS 105560.KS 114800.KS 132030.KS 148070.KS "
                           "229200.KS 251340.KS 261240.KS 261250.KS AUDUSD=X CL=F ES=F EURUSD=X GC=F KRW=X NQ=F "
                           "USDJPY=X ZN=F").split(),
}
REPLAY_FILES = ("days.csv", "fills.jsonl", "summary.json", "trades.jsonl")
problems, written = [], []


def stop(msg):
    problems.append(msg)
    print("  STOP  " + msg)


def ok(msg):
    print("  ok    " + msg)


def info(msg):
    print("  info  " + msg)


def sha(b):
    return hashlib.sha256(b).hexdigest().upper()


def git(repo, *args):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
    return r.returncode, r.stdout.decode("utf-8", "replace").strip()


def blob(repo, rev, rel):
    if subprocess.run(["git", "-C", str(repo), "cat-file", "-e", f"{rev}:{rel}"], capture_output=True).returncode:
        return None
    r = subprocess.run(["git", "-C", str(repo), "cat-file", "blob", f"{rev}:{rel}"], capture_output=True)
    if r.returncode:
        raise SystemExit(f"git cat-file blob {rev}:{rel} failed in {repo}")
    return r.stdout


def style(b):
    lf, crlf = b.count(b"\n"), b.count(b"\r\n")
    if lf == 0 and b"\r" not in b:
        return ""
    if crlf == lf and b.count(b"\r") == crlf:
        return "\r\n"
    if crlf == 0 and b"\r" not in b:
        return "\n"
    return "mixed"


def name(nl):
    return {"\r\n": "CRLF", "\n": "LF", "": "one line"}.get(nl, nl)


def rows(n):
    return f"{n} row" + ("" if n == 1 else "s")


def dump(d, nl):
    return json.dumps(d, indent=1, default=str).replace("\n", nl or "\n").encode("ascii")


def engine_format(b):
    """(dict, line style) if b is exactly what save_bars() writes, else (None, reason)."""
    nl = style(b)
    if nl == "mixed":
        return None, "mixed line breaks"
    try:
        d = json.loads(b.decode("ascii"))
    except (UnicodeDecodeError, ValueError) as e:
        return None, f"not ASCII JSON ({e.__class__.__name__})"
    if not isinstance(d, dict):
        return None, "not a JSON object"
    if dump(d, nl) != b:
        return None, "not in json.dumps(indent=1) form"
    return d, nl


def read_hashes(p, tag):
    """11.1 lines '<sha256>  <path>'; a path given from the tag clone's root down is made relative."""
    root = str(tag).replace("\\", "/").rstrip("/").lower() + "/"
    raw = Path(p).read_bytes()
    text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig", "replace")
    out = {}
    for line in text.splitlines():
        m = re.match(r"^\s*([0-9A-Fa-f]{64})\s+(\S.*?)\s*$", line)
        if m:
            rel = m.group(2).replace("\\", "/")
            out[rel[len(root):] if rel.lower().startswith(root) else rel] = m.group(1).upper()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--main", required=True)
    ap.add_argument("--hashes", required=True)
    ap.add_argument("--snapshot", required=True)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    tag, mainc, snap = Path(a.tag), Path(a.main), a.snapshot
    print(f"mode: {'WRITE' if a.write else 'DRY RUN (writes nothing)'}")

    print("[sources]")
    want = read_hashes(a.hashes, tag)
    expected = set()
    for d in PROFILES:
        expected |= {f"{d}/replay_holdout/{f}" for f in REPLAY_FILES}
        expected |= {f"{d}/verdict.json", f"{d}/data/MANIFEST.json", f"{d}/data/{snap}.csv.gz"}
    if set(want) != expected:
        stop(f"11.1 hash list: {len(want)} lines; missing {sorted(expected - set(want))}, extra {sorted(set(want) - expected)}")
        return finish(a)
    ok("11.1 hash list: the 14 expected paths")
    code, head = git(tag, "rev-parse", "HEAD")
    if code or head != TAG_COMMIT:
        stop(f"tag clone HEAD is {head!r}, want {TAG_COMMIT}")
        return finish(a)
    ok(f"tag clone HEAD {TAG_COMMIT[:12]}")
    changed = [rel for rel in sorted(want) if not (tag / rel).is_file() or sha((tag / rel).read_bytes()) != want[rel]]
    if changed:
        stop(f"tag clone files differ from 11.1 or are missing: {changed}")
        return finish(a)
    ok("tag clone: all 14 files equal their 11.1 sha256")
    code, branch = git(mainc, "rev-parse", "--abbrev-ref", "HEAD")
    c1, mh = git(mainc, "rev-parse", "HEAD")
    c2, om = git(mainc, "rev-parse", "origin/main")
    if code or c1 or c2 or branch in ("HEAD", "main") or branch.startswith("claude/") or mh != om:
        stop(f"main clone: branch {branch!r}, HEAD {mh[:12]}, origin/main {om[:12]}; want a new branch at origin/main")
        return finish(a)
    ok(f"main clone: branch {branch}, HEAD = origin/main {om[:12]}")

    plans = []
    for d, tickers in PROFILES.items():
        n_tickers = len(tickers)
        rel = f"{d}/data/MANIFEST.json"
        print(f"[{d}]")
        src = (tag / rel).read_bytes()
        src_d, src_nl = engine_format(src)
        if src_d is None:
            stop(f"readout {rel}: {src_nl}")
            continue
        ok(f"readout MANIFEST.json: sha256 = 11.1, engine format ({name(src_nl)}), {rows(len(src_d))}")
        if list(src_d)[-1:] != [snap]:
            stop(f"readout MANIFEST.json: {snap} is not its last row")
            continue
        row = src_d[snap]
        checks = [row.get("file") == f"{snap}.csv.gz", row.get("tickers") == tickers,
                  row.get("source") == "yfinance", row.get("interval") == "5m", row.get("period") == "60d",
                  str(row.get("saved_utc", ""))[:10].replace("-", "") == snap[-8:]]
        if not all(checks):
            stop(f"row {snap}: file/tickers/source/interval/period/saved_utc not as the readout writes them: {checks}")
            continue
        ok(f"row {snap}: the {n_tickers} tickers of a complete pull, yfinance 5m 60d, saved {row['saved_utc']}, rows {row.get('rows')}")
        if str(row.get("sha256", "")).upper() != want[f"{d}/data/{snap}.csv.gz"]:
            stop(f"row {snap}: its sha256 is not the 11.1 hash of the snapshot .csv.gz")
            continue
        ok("row sha256 = 11.1 hash of the snapshot .csv.gz")
        old = blob(tag, "HEAD", rel)
        if old is None:
            tag_d = None
            if list(src_d) != [snap]:
                stop("the tag does not track MANIFEST.json, yet the readout's file has other rows")
                continue
            ok("the tag does not track MANIFEST.json; the readout's file holds only this row")
        else:
            tag_d, tag_nl = engine_format(old)
            if tag_d is None:
                stop(f"tag HEAD {rel}: {tag_nl}")
                continue
            rest = {k: v for k, v in src_d.items() if k != snap}
            if snap in tag_d or list(rest) != list(tag_d) or rest != tag_d:
                stop("the readout changed rows other than its own, or the tag already had this row")
                continue
            ok(f"the readout added this one row and changed none of the tag's {rows(len(tag_d))}")

        base = blob(mainc, "HEAD", rel)
        dst = mainc / rel
        if base is None:
            if tag_d is not None:
                stop(f"main does not track {rel}, but the tag does")
                continue
            new = src
            info("main does not track MANIFEST.json either: the new file is the readout's file, byte for byte")
            diff_from = []
        else:
            main_d, main_nl = engine_format(base)
            if main_d is None:
                stop(f"main HEAD {rel}: {main_nl}")
                continue
            if snap in main_d:
                stop(f"main HEAD {rel} already has a row {snap}")
                continue
            ok(f"main HEAD MANIFEST.json: {rows(len(main_d))}, engine format ({name(main_nl)}), no {snap} row")
            if tag_d is not None:
                only_main = [k for k in main_d if k not in tag_d]
                only_tag = [k for k in tag_d if k not in main_d]
                differ = [k for k in main_d if k in tag_d and main_d[k] != tag_d[k]]
                same_order = list(main_d) == list(tag_d)
                info(f"main vs tag rows: {len(only_main)} only in main, {len(only_tag)} only in the tag, "
                     f"{len(differ)} different, same order: {'yes' if same_order else 'no'}")
            new_d = dict(main_d)
            new_d[snap] = row
            new = dump(new_d, main_nl or src_nl)
            back = json.loads(new.decode("ascii"))
            if list(back) != list(main_d) + [snap] or any(back[k] != main_d[k] for k in main_d) or back[snap] != row:
                stop("merge self-check failed")
                continue
            ok(f"after merge: main's {rows(len(main_d))} unchanged and in order, this row added last, equal to the readout's")
            diff_from = base.decode("ascii").splitlines()
        a_lines = diff_from
        b_lines = new.decode("ascii").splitlines()
        pre = 0
        while pre < min(len(a_lines), len(b_lines)) and a_lines[pre] == b_lines[pre]:
            pre += 1
        suf = 0
        while (suf < min(len(a_lines), len(b_lines)) - pre
               and a_lines[len(a_lines) - 1 - suf] == b_lines[len(b_lines) - 1 - suf]):
            suf += 1
        removed = a_lines[pre:len(a_lines) - suf]
        added = b_lines[pre:len(b_lines) - suf]
        print(f"  ---- diff of {rel}: main HEAD -> after merge (lines {pre + 1}..) ----")
        for x in a_lines[max(pre - 1, 0):pre]:
            print("  |  " + x)
        for x in removed:
            print("  | -" + x)
        for x in added:
            print("  | +" + x)
        for x in a_lines[len(a_lines) - suf:][:2]:
            print("  |  " + x)
        print("  ---- end of diff ----")
        if not diff_from:
            shape = (len(removed), len(added)) == (0, n_tickers + 17)
        elif diff_from == ["{}"]:
            shape = (len(removed), len(added)) == (1, n_tickers + 17)
        else:
            shape = ((len(removed), len(added)) == (0, n_tickers + 15)
                     and added[:2] == [" },", f' "{snap}": {{'])
        if not shape:
            stop(f"diff shape: {len(removed)} removed, {len(added)} added; not the one-row append expected")
            continue
        ok(f"diff shape: {len(removed)} line(s) removed, {len(added)} added = the one-row append")
        eq = "equal" if sha(new) == want[rel] else "different (main's rows or line breaks differ from the tag's)"
        info(f"merged file sha256 {sha(new)[:16]}..., to the 11.1 MANIFEST.json hash: {eq}")
        cur = dst.read_bytes() if dst.is_file() else None
        if cur == new:
            state = "already written (identical)"
        elif cur == base:
            state = "not written yet"
        else:
            stop(f"{rel} in the main clone is neither main's HEAD version nor the merge result")
            continue
        info(f"state: {state}")
        plans.append((dst, new, state))

    if a.write and not problems:
        for dst, new, state in plans:
            if state == "not written yet":
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(new)
                if dst.read_bytes() != new:
                    stop(f"{dst}: read-back differs")
                else:
                    written.append(dst)
                    print(f"  WROTE {dst} sha256 {sha(new)}")
    return finish(a)


def finish(a):
    if problems:
        print(f"RESULT: STOP ({len(problems)} problem(s)); files written: {len(written)}. Send these STOP lines to Claude.")
        return 1
    print("RESULT: OK, " + (f"write mode, files written now: {len(written)}" if a.write else "dry run, nothing written"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
'@
[System.IO.File]::WriteAllText("$env:USERPROFILE\QUANTGEN-h2-tools\h2_manifest_merge.py", $code, (New-Object System.Text.UTF8Encoding($false)))
"written: $($code.Length) chars"
```

- 기대: `written: <숫자> chars`. 숫자는 줄바꿈 방식에 따라 다릅니다. 내용은 10.3에서 확인합니다.

### 10.2 `h2_record_check.py` (짧은 기록 점검)

```powershell
$code = @'
"""H2 main commit (H-D11): check the short record file against the copied verdict.json files.

Prints ok/STOP lines only, never the verdict lines themselves. Reads only.
argv: <main clone> <record in the main clone> <record in the private copy>
"""
import json
import os
import sys
from pathlib import Path

WANT = ["H2 holdout readout record (H-D11)", "yfinance: 1.4.1",
        "start_utc: 2026-11-05T06:45:16Z", "end_utc: 2026-11-05T06:55:54Z"]
SNAP = "holdout_5m_60d_20261105"
problems = []


def check(cond, msg):
    print(("  ok    " if cond else "  STOP  ") + msg)
    if not cond:
        problems.append(msg)


def gate_line(v):
    """paper_live/verdict.py main(), the H2 print, word for word."""
    h2 = v["H2"]
    return (f"H2 cost gate ({v['profile']}): {h2['status']}"
            + (f" ({h2['sessions']} of {h2['planned']} sessions)" if "planned" in h2 else "")
            + (f"; mean {h2['mean_diff']:+.2f} a session, p {h2['p_one_sided']:.3f}" if "p_one_sided" in h2 else ""))


def main():
    mainc, rec, private = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    raw = rec.read_bytes()
    check(raw == private.read_bytes(), "record file: same bytes as the private copy")
    if raw.startswith(b"\xef\xbb\xbf"):
        print("  info  record file starts with a UTF-8 byte-order mark (kept as is)")
        raw = raw[3:]
    text = raw.decode("utf-8", "replace")
    lines = text.splitlines()
    check(len(lines) == 6, f"record file: {len(lines)} lines (want 6)")
    for i, w in enumerate(WANT):
        check(i < len(lines) and lines[i] == w, f"record line {i + 1}: '{w}'")
    for i, d, prof in ((4, "paper_live/out", "base"), (5, "paper_live/out_krx", "krx")):
        v = json.loads((mainc / d / "verdict.json").read_text(encoding="utf-8"))
        h2 = v.get("H2", {})
        check(v.get("profile") == prof, f"{d}/verdict.json: profile {prof}")
        check(h2.get("status") in ("confirmed", "not confirmed"), f"{d}/verdict.json: H2 final")
        check(h2.get("sessions") == 10 and h2.get("days") == ["2026-10-21", "2026-11-03"],
              f"{d}/verdict.json: 10 sessions 2026-10-21..2026-11-03")
        check(h2.get("snapshot") == SNAP, f"{d}/verdict.json: snapshot {SNAP}")
        check(i < len(lines) and lines[i] == gate_line(v),
              f"record line {i + 1}: equals verdict.py's H2 line rebuilt from {d}/verdict.json")
        print(f"  info  {d}/verdict.json frozen_file: {v.get('frozen_file')}")
    for var in ("COMPUTERNAME", "USERDOMAIN", "USERNAME"):
        val = os.environ.get(var, "")
        check(not val or val.lower() not in text.lower(), f"record file: no {var}")
    if problems:
        print(f"RESULT: STOP ({len(problems)} problem(s)). Send these STOP lines to Claude.")
        return 1
    print("RESULT: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
'@
[System.IO.File]::WriteAllText("$env:USERPROFILE\QUANTGEN-h2-tools\h2_record_check.py", $code, (New-Object System.Text.UTF8Encoding($false)))
"written: $($code.Length) chars"
```

- 기대: `written: <숫자> chars`.

### 10.3 붙여 넣기가 온전한지

```powershell
$U = $env:USERPROFILE; $py = "$U\QUANTGEN-h2venv\Scripts\python.exe"; if (-not (Test-Path -LiteralPath $py)) { $py = (Get-Command python).Source }
foreach ($f in "h2_manifest_merge.py", "h2_record_check.py") {
  & $py -I -B -c "import hashlib, sys; b = open(sys.argv[1], 'rb').read().replace(b'\r\n', b'\n').lstrip(b'\xef\xbb\xbf').rstrip(b'\n'); print(hashlib.sha256(b).hexdigest()[:16], sys.argv[1])" "$U\QUANTGEN-h2-tools\$f"
}
```

- 기대 두 줄:
  - `0f6685cb36a0c7f1 C:\Users\<사용자>\QUANTGEN-h2-tools\h2_manifest_merge.py`
  - `c067d316fda5ee5f C:\Users\<사용자>\QUANTGEN-h2-tools\h2_record_check.py`
- 줄바꿈 방식과 BOM은 빼고 비교합니다. 다르면 그 스크립트의 블록을 다시 붙여 넣습니다.
- 메모장으로 만들어도 됩니다(스크립트 부분만 붙여 넣고 UTF-8로 저장). 그때도 이 점검을 합니다.

## 11. Step 6. 산출물 10개 복사 (태그 클론 → 새 main 클론)

```powershell
$U = $env:USERPROFILE; $tag = "$U\QUANTGEN-studies"; $main = "$U\QUANTGEN-h2-main"; $n = 0
foreach ($d in "paper_live\out", "paper_live\out_krx") {
  New-Item -ItemType Directory -Force -Path "$main\$d\replay_holdout" | Out-Null
  foreach ($f in "days.csv", "fills.jsonl", "summary.json", "trades.jsonl") {
    Copy-Item -LiteralPath "$tag\$d\replay_holdout\$f" -Destination "$main\$d\replay_holdout\$f"; $n++
  }
  Copy-Item -LiteralPath "$tag\$d\verdict.json" -Destination "$main\$d\verdict.json"; $n++
}
"copied $n"
```

- 기대: `copied 10`.
- 태그 클론에서는 읽기만 합니다(`Copy-Item`은 원본을 바꾸지 않음). `.csv.gz`와 `MANIFEST.json`은 복사하지 않습니다.

## 12. Step 7. `MANIFEST.json` 행 합치기

### 12.1 dry run (아무것도 쓰지 않음)

```powershell
$U = $env:USERPROFILE; $py = "$U\QUANTGEN-h2venv\Scripts\python.exe"; if (-not (Test-Path -LiteralPath $py)) { $py = (Get-Command python).Source }
& $py -I -B "$U\QUANTGEN-h2-tools\h2_manifest_merge.py" --tag "$U\QUANTGEN-studies" --main "$U\QUANTGEN-h2-main" --hashes "$U\QUANTGEN-h2-tools\hashes_11_1.txt" --snapshot holdout_5m_60d_20261105
"exit code: $LASTEXITCODE"
```

- 기대(차례로):
  - `mode: DRY RUN (writes nothing)`
  - `[sources]` 아래 `ok` 4줄: 해시 목록 14개, 태그 클론 HEAD `eacd57d2b082`, 14개 파일 = 실행표 11.1, main 클론 `branch owner/h2-readout-outputs-20261105, HEAD = origin/main <해시>`
  - `[paper_live/out]` 아래:
    - `ok    readout MANIFEST.json: sha256 = 11.1, engine format (CRLF), <n> rows`
    - `ok    row holdout_5m_60d_20261105: the 27 tickers of a complete pull, yfinance 5m 60d, saved 2026-11-05T06:..., rows <n>`
    - `ok    row sha256 = 11.1 hash of the snapshot .csv.gz`
    - `ok    the readout added this one row and changed none of the tag's <n> rows`
    - `ok    main HEAD MANIFEST.json: <n> rows, engine format (CRLF), no holdout_5m_60d_20261105 row`
    - `info  main vs tag rows: ...`
    - `ok    after merge: ...`
    - 차이(12.2에서 봄)
    - `ok    diff shape: 0 line(s) removed, 42 added = the one-row append`
    - `info  merged file sha256 ..., to the 11.1 MANIFEST.json hash: equal` 또는 `different (...)`. **어느 쪽인지 적어 둡니다**(14절에서 씀)
    - `info  state: not written yet`
  - `[paper_live/out_krx]` 아래 같은 줄들. 종목 21개, 더한 줄 36개.
  - `RESULT: OK, dry run, nothing written`
  - `exit code: 0`
- 스크립트 출력의 "11.1"은 실행표 11.1의 해시 목록입니다.
- main과 태그 모두 파일을 추적하지 않으면 `the tag does not track MANIFEST.json; ...`와 `info  main does not track MANIFEST.json either: ...`가 나오고, 더한 줄이 44개, 38개입니다. 정상입니다.
- `main HEAD MANIFEST.json` 줄에 `(LF)`가 나와도 정상입니다. 스크립트는 main 파일의 줄바꿈을 따릅니다.
- `STOP`이 하나라도 있으면 4절대로 멈춥니다.

### 12.2 차이 보기 (소유자가 눈으로)

프로필마다 `---- diff of ... ----`와 `---- end of diff ----` 사이를 봅니다. 스크립트는 줄 앞에 세로 막대와 빈칸을 붙여 찍습니다. 그 뒤의 첫 글자가 빈칸이면 바뀌지 않는 줄, `-`이면 지우는 줄, `+`이면 더하는 줄입니다.

- 맨 위: 바뀌지 않는 줄 하나(앞 행의 마지막 줄).
- `-` 줄: 없어야 합니다.
- 첫 두 `+` 줄: `+ },`와 `+ "holdout_5m_60d_20261105": {`.
- 그다음 `+` 줄: `"file": "holdout_5m_60d_20261105.csv.gz"`, `"sha256": "<소문자 64자>"`(실행표 11.1의 `.csv.gz` 해시를 소문자로 쓴 값), `"tickers": [`, 종목 줄(base 27개, krx 21개), `],`, `"rows"`, `"first"`, `"last"`, `"saved_utc"`, `"source": "yfinance"`, `"interval": "5m"`, `"period": "60d"`, `"start": null`, `"end": null`.
- 맨 아래: 바뀌지 않는 줄 두 개(` }`와 `}`).
- 행 밖의 줄이 바뀌거나 지워지면 멈춥니다.

### 12.3 쓰기

```powershell
$U = $env:USERPROFILE; $py = "$U\QUANTGEN-h2venv\Scripts\python.exe"; if (-not (Test-Path -LiteralPath $py)) { $py = (Get-Command python).Source }
& $py -I -B "$U\QUANTGEN-h2-tools\h2_manifest_merge.py" --tag "$U\QUANTGEN-studies" --main "$U\QUANTGEN-h2-main" --hashes "$U\QUANTGEN-h2-tools\hashes_11_1.txt" --snapshot holdout_5m_60d_20261105 --write
"exit code: $LASTEXITCODE"
```

- 기대: 첫 줄 `mode: WRITE`, 12.1과 같은 점검 줄과 차이, 그리고
  - `  WROTE C:\Users\<사용자>\QUANTGEN-h2-main\paper_live\out\data\MANIFEST.json sha256 <64자>`
  - `  WROTE C:\Users\<사용자>\QUANTGEN-h2-main\paper_live\out_krx\data\MANIFEST.json sha256 <64자>`
  - `RESULT: OK, write mode, files written now: 2`
  - `exit code: 0`
- 한 번 더 돌리면 `state: already written (identical)`와 `files written now: 0`이 나옵니다. 정상입니다.

### 12.4 git이 보는 차이

```powershell
Set-Location "$env:USERPROFILE\QUANTGEN-h2-main"
git diff --stat -- paper_live/out/data/MANIFEST.json paper_live/out_krx/data/MANIFEST.json
```

- 기대:
  - `paper_live/out/data/MANIFEST.json     | 42 ++++...`
  - `paper_live/out_krx/data/MANIFEST.json | 36 ++++...`
  - ` 2 files changed, 78 insertions(+)` (지운 줄 없음)
- main이 이 파일을 추적하지 않던 경우(12.1의 `main does not track`)는 출력이 없습니다. 15절에서 `??`로 보입니다.

## 13. Step 8. 짧은 기록 파일

### 13.1 복사

```powershell
$U = $env:USERPROFILE
Copy-Item -LiteralPath "$U\QUANTGEN-h2-private\H2_READOUT_RECORD.txt" -Destination "$U\QUANTGEN-h2-main\paper_live\H2_READOUT_RECORD_2026-11-05.txt"
Test-Path -LiteralPath "$U\QUANTGEN-h2-main\paper_live\H2_READOUT_RECORD_2026-11-05.txt"
```

- 기대: `True`.
- 비공개 사본의 원본은 그대로 둡니다.

### 13.2 점검

```powershell
$U = $env:USERPROFILE; $py = "$U\QUANTGEN-h2venv\Scripts\python.exe"; if (-not (Test-Path -LiteralPath $py)) { $py = (Get-Command python).Source }
& $py -I -B "$U\QUANTGEN-h2-tools\h2_record_check.py" "$U\QUANTGEN-h2-main" "$U\QUANTGEN-h2-main\paper_live\H2_READOUT_RECORD_2026-11-05.txt" "$U\QUANTGEN-h2-private\H2_READOUT_RECORD.txt"
"exit code: $LASTEXITCODE"
```

- 기대: `ok` 19줄, `info` 2줄, `RESULT: OK`, `exit code: 0`.
  - `ok    record file: same bytes as the private copy`
  - `ok    record file: 6 lines (want 6)`
  - `ok    record line 1: 'H2 holdout readout record (H-D11)'`, line 2 `yfinance: 1.4.1`, line 3 `start_utc: 2026-11-05T06:45:16Z`, line 4 `end_utc: 2026-11-05T06:55:54Z`
  - 프로필마다: `profile`, `H2 final`, `10 sessions 2026-10-21..2026-11-03`, `snapshot holdout_5m_60d_20261105`, `record line 5`(또는 6)`: equals verdict.py's H2 line rebuilt from .../verdict.json`
  - `info  paper_live/out/verdict.json frozen_file: C:\Users\<사용자>\QUANTGEN-studies\paper_live\out\HYPOTHESES_frozen.json`(krx도 한 줄)
  - `ok    record file: no COMPUTERNAME`, `no USERDOMAIN`, `no USERNAME`
- 이 스크립트는 판정 줄 자체를 화면에 찍지 않습니다. 5, 6줄이 `verdict.json`에서 `verdict.py`의 출력 형식대로 다시 만든 줄과 글자까지 같은지만 봅니다(공개 기록 3번의 확인).
- 1~4줄의 기대값은 실행표 12절의 형식과 판독 사실입니다. 다르게 나오면 멈춥니다. 기록 파일을 고칠지는 main 세션과 함께 정합니다.

## 14. Step 9. 실행표 11.1 해시와 바이트 대조 (새 main 클론)

```powershell
$U = $env:USERPROFILE; $tag = "$U\QUANTGEN-studies"; $main = "$U\QUANTGEN-h2-main"; $tools = "$U\QUANTGEN-h2-tools"
$want = @{}
Get-Content -LiteralPath "$tools\hashes_11_1.txt" | ForEach-Object {
  if ($_ -match '^\s*([0-9A-Fa-f]{64})\s+(\S.*?)\s*$') {
    $rel = $matches[2]
    if ($rel.StartsWith("$tag\", [System.StringComparison]::OrdinalIgnoreCase)) { $rel = $rel.Substring($tag.Length + 1) }
    $want[$rel] = $matches[1].ToUpper()
  }
}
foreach ($rel in ($want.Keys | Sort-Object)) {
  $p = Join-Path $main $rel
  if ($rel -like "*.csv.gz") { "{0}  {1}" -f $(if (Test-Path -LiteralPath $p) { "STOP" } else { "ABSENT-OK" }), $rel; continue }
  $h = (Get-FileHash -Algorithm SHA256 -LiteralPath $p).Hash
  if ($rel -like "*MANIFEST.json") { "{0}  {1}" -f $(if ($h -eq $want[$rel]) { "OK  " } else { "MERGED" }), $rel; continue }
  "{0}  {1}" -f $(if ($h -eq $want[$rel]) { "OK  " } else { "DIFF" }), $rel
}
```

- 기대 14줄:
  - `OK  ` 10줄: `replay_holdout` 8개와 `verdict.json` 2개. 태그 클론의 원본과 바이트가 같다는 확인입니다.
  - `ABSENT-OK` 2줄: 스냅샷 `.csv.gz`가 새 main 클론에 없습니다(H-D6).
  - `MANIFEST.json` 2줄: 12.1이 `equal`이라 한 프로필은 `OK  `, `different`라 한 프로필은 `MERGED`. 둘 다 정상입니다. `MERGED`이면 행 단위 확인은 12.1의 스크립트가 이미 했습니다(행 = 판독의 행, 행의 sha256 = `.csv.gz`의 실행표 11.1 해시).
- `DIFF`나 `STOP`이 있으면 멈춥니다.

## 15. Step 10. 바뀐 파일 목록

```powershell
Set-Location "$env:USERPROFILE\QUANTGEN-h2-main"
git status --porcelain --untracked-files=all
```

- 기대: 정확히 13줄.

```
 M paper_live/out/data/MANIFEST.json
 M paper_live/out/verdict.json
 M paper_live/out_krx/data/MANIFEST.json
 M paper_live/out_krx/verdict.json
?? paper_live/H2_READOUT_RECORD_2026-11-05.txt
?? paper_live/out/replay_holdout/days.csv
?? paper_live/out/replay_holdout/fills.jsonl
?? paper_live/out/replay_holdout/summary.json
?? paper_live/out/replay_holdout/trades.jsonl
?? paper_live/out_krx/replay_holdout/days.csv
?? paper_live/out_krx/replay_holdout/fills.jsonl
?? paper_live/out_krx/replay_holdout/summary.json
?? paper_live/out_krx/replay_holdout/trades.jsonl
```

- 12.1에서 `main does not track MANIFEST.json`이 나왔으면 두 `MANIFEST.json`이 ` M` 대신 `??`로 아래쪽에 나옵니다.
- `replay_holdout` 파일이 ` M`이면 멈춥니다(4절). `.csv.gz`가 보이면 멈춥니다.

## 16. Step 11. 스테이징 (경로를 하나씩)

```powershell
Set-Location "$env:USERPROFILE\QUANTGEN-h2-main"
git add -- paper_live/H2_READOUT_RECORD_2026-11-05.txt paper_live/out/verdict.json paper_live/out_krx/verdict.json paper_live/out/data/MANIFEST.json paper_live/out_krx/data/MANIFEST.json paper_live/out/replay_holdout/days.csv paper_live/out/replay_holdout/fills.jsonl paper_live/out/replay_holdout/summary.json paper_live/out/replay_holdout/trades.jsonl paper_live/out_krx/replay_holdout/days.csv paper_live/out_krx/replay_holdout/fills.jsonl paper_live/out_krx/replay_holdout/summary.json paper_live/out_krx/replay_holdout/trades.jsonl
git diff --cached --name-status
git status --porcelain --untracked-files=all
```

- 기대: `git add`는 출력 없음. 이어서 13줄:

```
A	paper_live/H2_READOUT_RECORD_2026-11-05.txt
M	paper_live/out/data/MANIFEST.json
A	paper_live/out/replay_holdout/days.csv
A	paper_live/out/replay_holdout/fills.jsonl
A	paper_live/out/replay_holdout/summary.json
A	paper_live/out/replay_holdout/trades.jsonl
M	paper_live/out/verdict.json
M	paper_live/out_krx/data/MANIFEST.json
A	paper_live/out_krx/replay_holdout/days.csv
A	paper_live/out_krx/replay_holdout/fills.jsonl
A	paper_live/out_krx/replay_holdout/summary.json
A	paper_live/out_krx/replay_holdout/trades.jsonl
M	paper_live/out_krx/verdict.json
```

- 그다음 `git status`도 13줄이고, 모든 줄의 첫 칸이 `A` 또는 `M`, 둘째 칸이 빈칸입니다(`A  ...`, `M  ...`). `??`나 ` M`이 남으면 멈춥니다.
- `MANIFEST.json`이 새 파일이었던 경우는 그 두 줄이 `A`입니다.

## 17. Step 12. 커밋

### 17.1 커밋 메시지 파일 `[확인 필요 #3, #4, #5]`

영문, ASCII만 씁니다(저장소의 커밋 메시지 관례, 7A.3 소유자 커밋 `fe37e82`, `563db54`의 형식). 공개 기록 문안은 18절의 PR 본문과 같은 내용입니다. 문안은 초안 15.1과 글자까지 같습니다.

```powershell
$msg = @'
paper_live: H2 holdout readout outputs, both profiles (roadmap 8-1)

The owner ran the pre-registered H2 cost-gate readout once per profile
on 2026-11-05, 06:45:16Z to 06:55:54Z, in a git clone of the tag
studies-of-record-2026-10-23 (commit eacd57d), with a venv pinned to
numpy 2.3.5, scipy 1.18.0 and pandas 2.3.3, and yfinance 1.4.1 (U3).
Both profiles reached a final H2 verdict (confirmed or not confirmed)
on all 10 sessions 2026-10-21..2026-11-03, snapshot
holdout_5m_60d_20261105. The results are in the files below and are
public from this commit on (H-D7).

Copied byte for byte from the tag clone; each sha256 equals the hash
the owner recorded right after the run:
- paper_live/out/replay_holdout/: days.csv, summary.json,
  trades.jsonl, fills.jsonl
- paper_live/out_krx/replay_holdout/: the same four files
- paper_live/out/verdict.json, paper_live/out_krx/verdict.json; their
  frozen_file field keeps the tag clone's absolute path, which names
  the owner's Windows user folder
Added:
- paper_live/out/data/MANIFEST.json and
  paper_live/out_krx/data/MANIFEST.json: one row each,
  holdout_5m_60d_20261105, equal to the row the readout wrote; the
  row's sha256 is the snapshot's. The snapshot .csv.gz stays private
  with the owner (H-D6).
- paper_live/H2_READOUT_RECORD_2026-11-05.txt: the short record
  (H-D11): both H2 verdict lines, the yfinance version, start and end
  time, no machine name.

Disclosures for the public record:
1. H-D13. While drafting the readout preparation on 2026-11-04, a
   Claude session called check (b) of tests/frozen_guard.py directly.
   It reads through git the tag's four code copies
   paper_live/out*/frozen_rule/{engine,config}.py and compares bytes;
   only the pass result was shown. The same session's Linux full run
   that day ran the guard suite over the same blobs (guard/test_b
   PASS). These are code copies, not holdout outputs. Owner ruling
   H-D13: keep it as a public record; Claude sessions may keep running
   the guard suite.
2. Before this commit, the owner pasted the base profile's replay
   output (its date lines and summary JSON) into a Claude chat once.
   H-D7 had limited what Claude receives before the main commit to
   validity items.
3. Windows PowerShell 5.1's transcript did not capture the Python
   output, so the record file's two verdict lines were rebuilt from
   each profile's verdict.json in paper_live/verdict.py's own print
   format, not copied from the screen. A check before this commit
   confirmed that each line equals that rebuild.
4. While writing the run sheet for this commit on 2026-11-05, a Claude
   agent ran git grep on origin/main with the pathspecs
   'paper_live/*.py' and 'grokteam/*.py', which also cover .py files
   under paper_live/out*/ and grokteam/out/. Lines from paper_live/out*
   were filtered out before display; under grokteam/out/ only lines of
   the code copy in frozen_book/ were shown, none from book/. Only .py
   files were searched, so no holdout output file was among them.
'@
[System.IO.File]::WriteAllText("$env:USERPROFILE\QUANTGEN-h2-tools\commit_msg.txt", $msg, (New-Object System.Text.UTF8Encoding($false)))
Get-Content "$env:USERPROFILE\QUANTGEN-h2-tools\commit_msg.txt" -TotalCount 1
```

- 기대: `paper_live: H2 holdout readout outputs, both profiles (roadmap 8-1)`.

### 17.2 커밋

```powershell
Set-Location "$env:USERPROFILE\QUANTGEN-h2-main"
git commit -F "$env:USERPROFILE\QUANTGEN-h2-tools\commit_msg.txt"
```

- 기대:
  - `[owner/h2-readout-outputs-20261105 <짧은 해시>] paper_live: H2 holdout readout outputs, both profiles (roadmap 8-1)`
  - ` 13 files changed, <n> insertions(+), <m> deletions(-)`
  - `create mode 100644 ...` 9줄(기록 파일 1, `replay_holdout` 8). `MANIFEST.json`이 새 파일이었으면 11줄.

### 17.3 커밋 점검 (push 전)

```powershell
Set-Location "$env:USERPROFILE\QUANTGEN-h2-main"
git log --oneline origin/main..HEAD
git diff --name-only origin/main HEAD
git diff --name-only origin/main HEAD | Select-String -SimpleMatch ".csv.gz"
git status --porcelain --untracked-files=all
git log -1 --format="%an <%ae>" HEAD
```

- 기대:
  1. 한 줄(방금 만든 커밋)
  2. 16절과 같은 13개 경로
  3. 출력 없음
  4. 출력 없음
  5. 8.3의 신원
- 커밋 뒤에는 12절의 스크립트를 다시 돌리지 않습니다. HEAD가 `origin/main`과 달라 `STOP`을 냅니다(무해하지만 혼동됩니다).

## 18. 공개 기록과 PR 본문

### 18.1 PR 제목

```
paper_live: H2 holdout readout outputs, both profiles (⑧-1)
```

### 18.2 PR 본문 `[확인 필요 #3, #4, #5]`

`<...>` 두 곳(8.2의 main 기준 커밋, 14절의 `OK`/`MERGED`)을 채워 붙여 넣습니다. 초안 16.2와 달라진 곳은 두 군데입니다: "병합" 절(2절 P-03, P-21), 그리고 main 기준 커밋 자리의 절 번호(초안 6.2 → 이 표 8.2).

```
## 요약

⑧-1 H2 홀드아웃 판독의 산출물을 main에 넣습니다(H-D5: 동결 해제 뒤 별도 클론에서 PR).

- 판독: 소유자가 2026-11-05 06:45:16Z~06:55:54Z에 태그 `studies-of-record-2026-10-23`(커밋 `eacd57d`)의 클론에서 프로필(base, krx)마다 재생 1번, 판정 1번을 실행했습니다.
- 인터프리터: 고정 버전 전용 venv(numpy 2.3.5, scipy 1.18.0, pandas 2.3.3), yfinance 1.4.1(U3).
- 유효성: 두 프로필 모두 H2 최종 판정(confirmed 또는 not confirmed), 10세션 2026-10-21..2026-11-03, 스냅샷 `holdout_5m_60d_20261105`.
- 결과는 아래 파일에 있고 이 PR부터 공개입니다(H-D7).
- main 기준 커밋: `<8.2에서 적은 짧은 해시>`

## 파일 13개

| 경로 | 넣은 방법 |
|---|---|
| `paper_live/out/replay_holdout/`, `paper_live/out_krx/replay_holdout/`의 `days.csv`, `summary.json`, `trades.jsonl`, `fills.jsonl` (8개) | 태그 클론에서 바이트 그대로. sha256이 판독 직후 기록한 해시와 같습니다 |
| `paper_live/out/verdict.json`, `paper_live/out_krx/verdict.json` | 같음. `frozen_file`에는 태그 클론의 절대 경로(소유자의 Windows 사용자 폴더 이름 포함)가 그대로 있습니다 |
| `paper_live/out/data/MANIFEST.json`, `paper_live/out_krx/data/MANIFEST.json` | `holdout_5m_60d_20261105` 행 하나씩만 더했습니다. 판독이 쓴 행과 같고, 행의 sha256이 스냅샷의 해시입니다. 스냅샷 `.csv.gz`는 넣지 않고 소유자가 비공개로 보관합니다(H-D6) |
| `paper_live/H2_READOUT_RECORD_2026-11-05.txt` | 짧은 기록(H-D11): 판정 줄 2개, yfinance 버전, 시작·끝 시각. 컴퓨터 이름 없음. 비공개 사본과 같은 바이트 |

## 소유자 PC에서 한 점검

- 태그 클론의 산출물 14개(스냅샷 포함)의 sha256 = 판독 직후 기록한 해시.
- `MANIFEST.json` 합치기 스크립트: dry run과 write 모두 `RESULT: OK`. 행 하나 추가 말고는 바뀐 줄이 없습니다.
- 짧은 기록 점검: `RESULT: OK`. 판정 줄이 `verdict.json`에서 `verdict.py`의 형식대로 다시 만든 줄과 같습니다.
- 새 main 클론: 복사한 10개의 sha256 = 기록한 해시, 스냅샷 `.csv.gz` 없음, `MANIFEST.json` 2개 `<OK 또는 MERGED>`.
- 커밋 1개, 파일 13개.

## 공개 기록

1. **H-D13 (guard 스위트).** 2026-11-04 판독 준비 문서를 쓰던 Claude 세션이 `tests/frozen_guard.py`의 검사 (b)를 직접 불렀습니다. 이 검사는 git으로 태그의 코드 사본 4개 `paper_live/out*/frozen_rule/{engine,config}.py`를 읽어 바이트를 비교합니다. 화면에는 통과 결과만 나왔습니다. 같은 세션의 그날 Linux 전체 실행도 guard 스위트로 같은 blob을 읽었습니다(`guard/test_b` PASS). 이 파일들은 코드 사본이고 홀드아웃 산출물이 아닙니다. 소유자 결정 H-D13: 공개 기록으로 남기고, Claude 세션의 guard 스위트 실행은 계속 허용합니다. 경위는 브랜치 `claude/h2-readout-prep-20261104`의 `docs/nautilus_bridge/H2_READOUT_PREP_2026-11-04.md` 머리말과 9.3에 있습니다.
2. **결과 일부를 이르게 전달함.** 이 커밋 전에 소유자가 base 프로필의 재생 출력(날짜 줄과 요약 JSON)을 Claude 채팅에 한 번 붙여 넣었습니다. H-D7은 main 커밋 전에는 Claude에게 유효성 항목만 보내기로 했습니다.
3. **판정 줄을 다시 만든 경위.** Windows PowerShell 5.1의 기록(transcript)에 Python 출력이 담기지 않았습니다. 그래서 짧은 기록 파일의 판정 줄 두 개는 화면에서 옮긴 것이 아니라 각 프로필의 `verdict.json`에서 `paper_live/verdict.py`의 출력 형식 그대로 다시 만든 것입니다. 커밋 전 점검에서 두 줄이 그렇게 다시 만든 줄과 같음을 확인했습니다.
4. **이 PR의 실행표를 쓰며 생긴 작업 규칙 이탈.** 2026-11-05 Claude 에이전트가 `origin/main`에서 `git grep`을 pathspec `paper_live/*.py`, `grokteam/*.py`로 돌렸습니다. 이 pathspec은 `paper_live/out*/`와 `grokteam/out/` 아래의 `.py` 파일도 덮습니다. `paper_live/out*`의 줄은 화면에 나오기 전에 걸러냈고, `grokteam/out/` 아래에서는 `frozen_book/`의 코드 사본 줄만 나왔으며 `book/`의 줄은 없었습니다. 검색 대상이 `.py` 파일뿐이라 홀드아웃 산출물 파일은 들어 있지 않았습니다.

## 병합

- main 세션(Claude)이 CI 통과 뒤 병합합니다("CI 통과 시 Claude 병합"). 소유자는 병합하지 않습니다.
- H-D5의 뒷부분(7A.5부터 Step 10 병합까지 main을 연구 브랜치에 합치지 않음)은 2026-11-19 Step 10 병합(`6e077dc`)으로 기간이 끝났습니다.
- 이 PR은 `paper_live/` 아래만 바꿉니다. 도는 검사는 `Compliance document review` 하나이고, 그 checkout은 `paper_live/`를 빼므로 이 파일들을 읽는 CI 단계는 없습니다. `Runtime packaging smoke`와 `Nautilus A2 registration`은 경로 필터 때문에, `Platform build`는 수동·태그 전용이라 돌지 않습니다. 준법 기준선은 바뀌지 않습니다(`paper_live/`는 준법 점검의 보관 폴더).
```

- 원하면 `## 결과` 절을 더해 짧은 기록 파일의 판정 줄 두 개를 붙여도 됩니다. PR을 여는 때는 push 뒤라 이미 공개 상태입니다.

## 19. Step 13. push (결과 공개)

push하면 결과가 공개됩니다. 17.3까지 모두 기대대로였는지 한 번 더 봅니다.

```powershell
Set-Location "$env:USERPROFILE\QUANTGEN-h2-main"
git push -u origin owner/h2-readout-outputs-20261105
git rev-parse HEAD origin/owner/h2-readout-outputs-20261105
```

- 기대(push):
  - `remote: Create a pull request for 'owner/h2-readout-outputs-20261105' on GitHub by visiting:`
  - `remote:      https://github.com/xkg4real/quantgen/pull/new/owner/h2-readout-outputs-20261105`
  - ` * [new branch]      owner/h2-readout-outputs-20261105 -> owner/h2-readout-outputs-20261105`
  - `branch 'owner/h2-readout-outputs-20261105' set up to track 'origin/owner/h2-readout-outputs-20261105'.`(git 버전에 따라 문구가 조금 다름)
- 기대(마지막 명령): 같은 40자 해시 두 줄.
- 거부되면 멈춥니다. `--force`를 쓰지 않습니다.

## 20. Step 14. PR 열기

1. 브라우저에서 엽니다: `https://github.com/xkg4real/quantgen/compare/main...owner/h2-readout-outputs-20261105?expand=1`
2. base가 `main`, compare가 `owner/h2-readout-outputs-20261105`인지 봅니다.
3. 제목에 18.1, 본문에 18.2(두 곳을 채운 것)를 붙여 넣습니다.
4. "Create pull request"를 누릅니다(초안 PR이 아님).

- 기대:
  - PR 번호(`#<번호>`)가 생깁니다. "Files changed"가 13입니다.
  - 충돌 표시가 없습니다("Able to merge" 또는 충돌 없음 안내).
  - 검사는 `Compliance document review / Document and source consistency` 하나가 돕니다. 다른 세 워크플로는 돌지 않습니다(2절 P-21). 정상입니다.
- **병합 버튼을 누르지 않습니다.** 병합은 main 세션이 합니다.

## 21. Step 15. main 세션에 알리기 (병합은 main 세션)

main 세션(QUANTGEN/MAIN, main에 PR을 병합하는 Claude 세션)에 아래를 보냅니다. push 뒤이므로 결과가 들어가도 되지만, 필요하지 않습니다.

```
[⑧-1 H2 산출물 main PR] PR #<번호> https://github.com/xkg4real/quantgen/pull/<번호>
브랜치 owner/h2-readout-outputs-20261105, 커밋 <17.2의 짧은 해시>, main 기준 <8.2의 짧은 해시>
파일 13개: replay_holdout 8, verdict.json 2(바이트 그대로), MANIFEST.json 2(행 하나씩 추가), paper_live/H2_READOUT_RECORD_2026-11-05.txt
점검: 7절 14개 OK / 12.1·12.3 RESULT OK(MANIFEST: <equal/different>) / 13.2 RESULT OK / 14절 OK 10, ABSENT-OK 2, MANIFEST <OK/MERGED> / 17.3 커밋 1개, 파일 13개, csv.gz 없음
5.2: 12-05 알림 h2-readout-deadline-warning <이미 꺼져 있었음/없었음/이번에 끔>
요청: CI(Compliance document review)가 통과하면 병합해 주세요("CI 통과 시 Claude 병합").
```

- main 세션이 할 일(이 표의 권고):
  - CI 통과를 확인하고 병합합니다. 충돌이나 CI 실패면 소유자에게 알리고 PR 내용은 바꾸지 않습니다.
  - 이 PR을 하부 세션 통합 PR에 묶지 않고 따로 병합합니다 `[확인 필요 #15]`.
  - 인계 원장에 병합을 기록합니다 `[확인 필요 #11]`.

## 22. 병합 뒤

- 소유자:
  - 지우지 않는 것: 태그 클론 `C:\Users\<사용자>\QUANTGEN-studies`, 비공개 사본 `C:\Users\<사용자>\QUANTGEN-h2-private`. 스냅샷 원본과 그 사본이 H-D6의 비공개 보관입니다. 같은 태그 클론을 ⑧-3에 쓸지는 그때 정합니다(준비 문서 6.8).
  - 지워도 되는 것: `C:\Users\<사용자>\QUANTGEN-h2-main`, `C:\Users\<사용자>\QUANTGEN-h2-tools` `[확인 필요 #10]`.
  - 초안 20절의 "연구 브랜치 Claude 세션에 한 줄 남기기"는 하지 않습니다. Step 10 병합으로 그 기간이 끝났습니다(2절 P-03).
- 바뀌는 것:
  - `tests/frozen_guard.py`의 대기 목록에서 H2 두 줄이 빠집니다(`:55-63`). GROKTEAM look이 남아 있으므로 조항 (d)(고정 버전 검사)는 그대로 살아 있습니다(`:85-91`, 준비 문서 1.4).
  - ⑧-4(분리 스펙 Phase 2)의 판독 선행 조건이 채워집니다. "archived evidence"를 무엇으로 볼지는 `[확인 필요 #7]`.

## 23. 하지 말 것

| # | 하지 말 것 | 근거 |
|---|---|---|
| 1 | 메인 클론 `C:\Users\<사용자>\OneDrive\Desktop\QUANTGEN`에서 복사, `checkout`, 커밋 | H-D5 "별도 클론". 그 클론의 지금 브랜치는 미검증(2절 P-04) |
| 2 | 태그 클론에서 `git add`, 커밋, 파일 이동·수정·삭제 | 산출물 원본(N15). 다시 돌리지 않으므로 대신할 원본이 없음(2절 P-30) |
| 3 | `.csv.gz` 커밋 | H-D6 |
| 4 | 기록(transcript) 원본 `h2_readout_transcript_*.txt` 커밋 | H-D11, 준비 문서 5.4 |
| 5 | `git add -A`, `git add .` | 경로를 하나씩 넣음(16절) |
| 6 | `MANIFEST.json` 손 편집, dry run을 보기 전에 `--write` | 3.2 |
| 7 | push 전에 결과 수치를 Claude 채팅에 붙여 넣기 | H-D7 |
| 8 | PR을 직접 병합 | main 세션 몫("CI 통과 시 Claude 병합") |
| 9 | `python -m tools.compliance.check --refresh-baseline` 실행, `docs/compliance/` 수정 | 이 PR은 준법 기준선과 무관(2절 P-17). 기준선은 main 세션이 묶음마다 한 번 고침 |
| 10 | `git push --force` | 4절 |
| 11 | 새 클론에서 `python -m paper_live.*` 실행 | main은 판독을 돌리지 않음(분리 스펙 3.1 3번) |

## 24. 체크리스트

- [ ] 5: 사용자 폴더가 H-D3의 자리, 태그 클론과 비공개 기록 `True`, 도구·새 main 폴더 `False`. 12-05 알림이 꺼져 있거나 없다(켜져 있었으면 껐다).
- [ ] 6: 도구 폴더를 새로 만들었다. 해시 목록 `paths: 14`. `$py`가 3.13.x.
- [ ] 7: 태그 클론 HEAD `eacd57d…`, `git status`가 `paper_live/out*/` 아래뿐, 14개 `OK`, 비공개 기록 파일 `True`.
- [ ] 8: `C:\Users\<사용자>\QUANTGEN-h2-main`을 GitHub `main`에서 새로 복제했다. `main`, HEAD = `origin/main`, 깨끗함, `.git` 폴더, `* -text`, 태그 커밋이 조상. main 기준 커밋을 적었다. 신원이 `563db54`와 같다.
- [ ] 9: 브랜치 `owner/h2-readout-outputs-20261105`(GitHub에 없던 이름).
- [ ] 10: 스크립트 두 개의 해시 앞 16자리가 기대와 같다.
- [ ] 11: `copied 10`.
- [ ] 12: dry run `RESULT: OK`, 차이가 행 하나 추가뿐(42/36, 또는 44/38). `equal`/`different`를 적었다. `--write` `RESULT: OK`. `git diff --stat`에 지운 줄 없음.
- [ ] 13: 기록 파일 복사, 점검 `RESULT: OK`.
- [ ] 14: `OK` 10, `ABSENT-OK` 2, MANIFEST 2줄이 12.1과 맞음.
- [ ] 15, 16: 정확히 13개 경로, 모두 스테이징.
- [ ] 17: 커밋 1개, 13개 파일, `.csv.gz` 없음, 트리 깨끗함.
- [ ] 19: push, 두 해시 같음.
- [ ] 20: PR을 열었다(13개 파일, 충돌 없음). 병합하지 않았다.
- [ ] 21: main 세션에 알렸다.
- [ ] 22: 태그 클론과 비공개 사본을 지우지 않았다.

## 25. 확인 필요 (소유자와 main 세션에 묻는 것)

이 표가 스스로 정하지 않은 것입니다. 명령과 문안은 아래 권고대로 적었습니다. 1~12번은 초안의 같은 번호이고, 13~16번은 이번에 새로 생겼습니다. 어느 것도 이 표가 결정하지 않았습니다.

| # | 질문 | 상태(12-01) | 권고 | 누가 |
|---|---|---|---|---|
| 1 | **짧은 기록 파일의 저장소 경로**(H-D11, 실행표 확인 필요 #4) | 열림. 결정 기록에서 찾지 못함 | `paper_live/H2_READOUT_RECORD_2026-11-05.txt`(3.1). 다른 안이면 13.1, 13.2, 15, 16절의 경로와 커밋 메시지, PR 본문의 경로를 바꿈 | 소유자 |
| 2 | **브랜치 이름** `owner/h2-readout-outputs-20261105` | 열림. 소유자 브랜치 관례가 아직 없음 | 이 이름. 에이전트 브랜치(`claude/`, `gpt/`)와 한눈에 구별됨 | 소유자 |
| 3 | **Claude 작성 표시.** 커밋 메시지와 PR 본문의 초안은 Claude가 썼지만 커밋과 PR은 소유자의 것 | 열림 | 7A.3 소유자 커밋(`fe37e82`, `563db54`)처럼 Claude 작성 표시 줄(`Co-Authored-By` 등)과 PR 꼬리말을 넣지 않음. 넣기로 하면 main 세션이 그 줄을 드림(이 표에는 적지 않음) | 소유자 |
| 4 | **공개 기록 4번**(11-05 실행표를 쓰며 생긴 작업 규칙 이탈) | 열림 | H-D13 선례대로 커밋 메시지와 PR 본문에 넣음. 빼기로 하면 두 문안에서 4번 단락을 지움 | 소유자 |
| 5 | **공개 기록 2번의 채팅.** 문안은 "a Claude chat"이라고만 적음 | 열림 | 소유자가 어느 세션인지 알면 덧붙임. 모르면 지금 문구 | 소유자 |
| 6 | **`verdict.json`의 `frozen_file`**(3.3) | 열림. 전제는 그대로(2절 P-28) | 바이트 그대로 커밋. 고치면 실행표 11.1 대조가 깨짐 | 소유자 |
| 7 | **Phase 2의 "archived evidence"**(준비 문서 D-6의 남은 부분, 실행표 확인 필요 #3) | 열림 | 이 커밋(산출물과 `MANIFEST.json` 행의 sha256)과 비공개 보관(태그 클론의 스냅샷 원본, 비공개 사본)을 합쳐 채운다고 보고, ⑧-4 스펙을 시작할 때 소유자 판정으로 `OWNER_RULINGS_LOG.md`에 남김 | 소유자 |
| 8 | **병합 뒤 Claude 세션이 커밋된 H2 산출물을 읽어도 되는지** | 열림. 병합 뒤 guard 스위트를 돌리면 `frozen_guard.py:59-60`이 커밋된 `verdict.json`의 H2 상태 칸을 읽음(H-D13이 허용한 실행) | 병합 뒤 ⑧-4 작업에 한해 허용한다고 소유자가 한 줄로 정함. 그 전까지 세션들은 지금 규칙(`paper_live/out*/` 안을 읽지 않음)을 지킴 | 소유자 |
| 9 | **준비 문서와 실행표, 이 표가 main에 없음** | 바뀜. 준비 문서·실행표·초안은 여전히 브랜치 `claude/h2-readout-prep-20261104`에만 있음. 이 표는 ⑧-1/c 브랜치에 있음 | 공개 기록 1번이 요지를 main 기록에 남기므로 소유자 PR은 그대로 두고, 이 문서들을 별도 문서 PR로 넣을지는 main 세션이 정함 | main 세션 |
| 10 | **정리 시점** | 열림 | 새 main 클론과 도구 폴더는 병합 뒤 지워도 됨. 판독 venv도 병합 뒤 지워도 됨(실행표 15절 3번은 main 커밋까지 두자고 했음). 태그 클론과 비공개 사본은 지우지 않음 | 소유자 |
| 11 | **원장 기록** | 바뀜. 판독은 원장 ⑧-1/b로 이미 기록됨. 초안 확인 필요 #11의 권고(ID ⑧-1로 `--done`)는 그대로 쓸 수 없음 | main 병합을 어느 ID로 기록할지(⑧-1 자체로 닫을지, 새 하위 ID를 둘지) main 세션이 정함. 이 표(⑧-1/c)의 기록도 main 세션 몫 | main 세션 |
| 12 | **소유자 PC에서 확인되지 않은 것** | 줄어듦. `git switch`와 GitHub push는 11-19에 확인됨(P-23, P-24), 공개 여부는 GH-1로 확인됨(P-05) | 남은 것: 새 클론의 로그인 창, 복제 시간, 8.3의 전역 git 신원, 실행표 11.1 해시의 보관 형식(6.2가 두 형식을 받음), 판독 venv가 남아 있는지(P-26). 다르게 나오면 그 단계에서 멈춤 | 소유자 화면 |
| 13 | **원장 ⑧-1/b의 "main 커밋은 H-D5를 기다림"** | 새로 생김. H-D5는 2026-11-04에 (가)로 답이 있고, 동결도 같은 날 풀렸고, H-D5가 묶던 기간도 11-19에 끝남 | 남은 소유자 결정은 없고, 실행 날짜만 소유자가 정한다고 읽음. 다른 결정을 기다리는 뜻이었다면 main 세션이 이 표를 고침 | main 세션, 소유자 |
| 14 | **12-05 알림 `h2-readout-deadline-warning`** | 새로 생김. H-D9("판독이 끝나면 끄고")대로 꺼졌는지 기록이 없음. 12-05 09:00 KST에 울림 | 5.2에서 확인하고, 켜져 있으면 끔(H-D9 그대로). 커밋 날짜와 상관없이 12-05 전에 확인 | 소유자 |
| 15 | **통합 PR과의 관계.** main 세션은 11-24부터 하부 세션 브랜치를 통합 PR로 묶음(`OWNER_RULINGS_LOG.md:2189`) | 새로 생김 | 소유자 PR은 소유자의 커밋이므로 묶지 않고 따로 병합. `paper_live/`만 바꿔 준법 기준선과 충돌하지 않음. 병합 차례는 main 세션이 정함 | main 세션 |
| 16 | **판독 사실 대조** | 새로 생김. yfinance 1.4.1과 시작·끝 시각은 초안에서 옮겼고 원장 ⑧-1/b 문구와 대조하지 않음(2절 P-07) | 13.2의 스크립트가 기록 파일 1~4줄로 확인함. 다르게 나오면 멈춤 | 소유자 화면 |

## 26. 근거와 Claude가 이 표를 쓰며 한 일

### 26.1 읽은 것

- 초안 브랜치 `origin/claude/h2-readout-prep-20261104`(끝 `a76af7d`)의 `docs/nautilus_bridge/H2_MAIN_COMMIT_SHEET_DRAFT_2026-11-05.md`, `H2_RUN_SHEET_2026-11-04.md`, `H2_READOUT_PREP_2026-11-04.md`(`git show`로 읽음).
- main `4054db4`: `docs/nautilus_bridge/OWNER_RULINGS_LOG.md`(H2, H-D, U1~U4, 동결, Step 10 병합, GH-1, 11-24 절), `REMAINING_WORK_2026-11-24.md`(⑧-1/c 행), `REMAINING_WORK_2026-10-27.md:118-136`, 분리 스펙, `docs/product/PILOT_OWNER_RUN_2026-11-11.md`(F 시작 조건 `:686`, F16~F22), `docs/platform/PLATFORM_EXPANSION_2026-11-17.md:47`(P3~F21 동결 그림), `docs/nautilus_bridge/OWNER_GUIDE_1-3_1-5_2026-10-27.md:34`, `README.md:79-82`, `tests/frozen_guard.py`, `paper_live/{engine,config,replay,verdict}.py`(코드만), `tools/compliance/check.py`, `.github/workflows/*.yml`, `.gitattributes`.

### 26.2 실행한 확인

| 확인 | 결과 |
|---|---|
| 판독 경로 파일의 sha256 앞 16자리(태그 / 11-04 `bb35b3b` / main `4054db4`) | `paper_live/engine.py` `642fc67b10399887`, `config.py` `dc712a9d167e6fb5`, `replay.py` `e83d86f77bd413dc`, `verdict.py` `769ab357be740a9e`, `power.py` `5bcf782fd04397a0`, `core/quant/gate_ledger.py` `018eaa960b2411dc`, `core/calendars/__init__.py` `39018920ce891312`. 세 곳 모두 같음 |
| 11-04와 main의 sha256이 같은 파일 | `tests/frozen_guard.py`, `.gitattributes`, `tools/compliance/check.py`, 분리 스펙. 다른 파일: `.github/workflows/runtime-smoke.yml`(경로 필터가 늘어남) |
| 태그와 커밋 | `studies-of-record-2026-10-23` → 태그 객체 `6e7c1f7…`, 커밋 `eacd57d…`(부모 없는 baseline 커밋). Claude의 클론은 얕은 클론이라 main의 조상 관계는 git으로 확인하지 못함(`--is-ancestor`가 1로 끝남). 문서 근거만 있어 2절 P-14는 미검증 |
| 소유자 커밋 `563db54`, `fe37e82`, Step 10 병합 `6e077dc` | 모두 main 역사 안에 있음 |
| 두 프로필의 종목 목록 | main의 `paper_live/config.py`를 `PAPER_PROFILE=base`, `krx`로 불러 계산. base 27, krx 21. 스크립트의 `PROFILES`와 같음 |
| 스크립트 점검 해시(10.3의 계산법) | 이 표의 두 스크립트: `0f6685cb36a0c7f1`, `c067d316fda5ee5f`. 초안의 기대값과 같음 |
| 스크립트 합성 시험(스크래치 폴더, 가짜 자료, 저장소 밖) | Linux, Python 3.13, git으로 세 경우(main 파일 = 태그 파일 CRLF / main에 태그 뒤 행 하나 / main이 LF): 세 경우 모두 dry run, `--write`, 재실행이 `RESULT: OK`, 차이 모양 42/36줄, `git diff --numstat` 지운 줄 0, 기록 점검 `ok` 19줄·`info` 2줄·`RESULT: OK`, 스테이징 전 상태 13줄. 첫 경우만 `equal`, 나머지는 `different`. "둘 다 추적하지 않음" 경우와 Windows·실제 파일은 돌리지 않음 |
| 준법 점검 | main에서 `python -B -m tools.compliance.check --check` → `consistency_status: PASS`(source 900개). 이 문서는 `docs/nautilus_bridge/` 아래라 점검 대상이 아님(`tools/compliance/check.py:105-108`) |
| 저장소의 도구 | main에서 `h2_manifest_merge`, `h2_record_check`, `H2_READOUT_RECORD`를 찾아 없음(`paper_live/out*`, `grokteam/out`, 보호 캐시 폴더는 pathspec에서 뺌) |

### 26.3 하지 않은 것

- `paper_live/out*/`와 `grokteam/out/` 안을 어느 ref에서도 열거나 목록을 보지 않았습니다. `git grep`은 pathspec에서 그 경로를 뺐습니다. guard 스위트도 돌리지 않았습니다. 그래서 이번 작업에는 공개 기록에 더할 이탈이 없습니다.
- 데이터 공급사, GitHub, 인계 브랜치(`handoff`)에 접속하지 않았습니다. 원장 ⑧-1/b의 내용은 main 세션이 전한 것입니다.
- 산출물을 커밋하지 않았고, 소유자의 결정이나 문턱을 바꾸지 않았습니다.
