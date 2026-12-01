# 과거 휴장표 서명 안내 한 장 (DS-16, 2026-12-01)

대상: 이 폴더의 `holidays_NYSE.yaml`(1990~2027), `holidays_KRX.yaml`(2015~2027). 서명은 **소유자만** 합니다. Claude는 서명 도구를 돌리지 않았고 `core/calendars/data/`와 `MANIFEST.yaml`을 고치지 않았습니다. 출처와 대조 결과는 `SOURCES.md`.

## 0. 서명 전에 먼저 정할 것 (막힘)

1. **기존 시험과의 충돌.** `tests/macro_m1_calendars.py`의 `test_cal02_2027_files_signed_before_2026_11_01`은 `holidays_KRX`·`holidays_NYSE`의 `signed_utc`가 2026-11-01 이전이기를 요구합니다. 두 파일을 새 버전(1.1.0)으로 다시 서명하면 이 시험이 **실패**합니다(서명 도구도 같은 경고를 냅니다). 서명 전에 메인이 시험을 "v1.0.0의 마감"으로 읽도록 고칠지(메인 몫, 코드 변경) 정해야 합니다.
2. **세트 버전.** MANIFEST 머리말: "re-signing any file raises the set version and needs a new set signature". 서명 도구는 파일 행만 고치고 세트 버전(1.0.0)과 세트 서명은 고치지 않습니다 → 손으로 1.1.0과 새 세트 서명.
3. **소유자 판단 두 가지.** NYSE 두 출처가 다른 5일(후보에서 뺌)을 넣을지, `kr_sessions`의 2017-11-16(수능 연기 전날, XKRX는 지연 개장)을 바꿀지(이 파일은 이번 후보에 없음).

## 1. 행 확인 (무엇을)

| 파일 | 확인할 것 | 어디서 |
|---|---|---|
| NYSE 1990~2024 (휴장·조기폐장 388행) | 해마다 휴장일과 13:00(또는 적힌 시각) 조기폐장 | NYSE Group 연간 휴장 공지 또는 NYSE 역대 휴장 목록 |
| KRX 2015~2025 (휴장 170행) | 해마다 휴장일(대체공휴일, 선거일, 임시공휴일, 근로자의 날, 연말 마지막 매매일) | KRX 휴장일 공지(해마다), 관공서의 공휴일에 관한 규정 |
| 2025~2027(NYSE), 2026~2027(KRX) | 손대지 않음: 이미 서명된 v1.0.0 행 그대로(시험이 확인) | - |

확인한 행은 `source_url`의 "UNVERIFIED (not opened): …"를 실제로 연 공식 주소로 바꾸고 `retrieved_at_utc`를 연 시각으로 고칩니다. 다른 행은 고치거나 지우고 `SOURCES.md`에 적습니다.

## 2. 서명 (어떤 명령으로, 저장소 루트, 위 0절이 정해진 뒤)

```
# 1) 후보를 서명 자리로 (서명된 v1.0.0을 대체)
copy docs\calendar_signoff\candidates\2026-12-01\holidays_NYSE.yaml core\calendars\data\holidays_NYSE.yaml
copy docs\calendar_signoff\candidates\2026-12-01\holidays_KRX.yaml  core\calendars\data\holidays_KRX.yaml
#    두 파일에서 version: 1.1.0-candidate -> 1.1.0, status 문장을 서명본 문장으로 (손 편집)

# 2) 검토한 내용의 지문 (서명 직전 다시 출력해 같은지 확인)
python -B -c "from core.calendars import store as s; from pathlib import Path as P; [print(f, s.content_md5(s.read_yaml(P('core/calendars/data')/(f+'.yaml')))) for f in ('holidays_NYSE','holidays_KRX')]"

# 3) 서명 (소유자만; SIGN 입력 요구)
python -m tools.sign_calendars --signer "<소유자 이름>" holidays_NYSE holidays_KRX --expect holidays_NYSE=<2)의 md5> --expect holidays_KRX=<2)의 md5>

# 4) MANIFEST.yaml 손 편집: 두 행의 test_ids에 새 시험 id 추가(변경 통제), 세트 version 1.1.0과 세트 signed_off_by / signed_utc
```

## 3. 확인 (서명 뒤)

```
python -B -m tests.calendar_candidates_acceptance      # 5 OK (서명된 행 범위가 그대로인지, 서명 세트가 MANIFEST와 맞는지)
python -B -m tests.macro_m1_calendars                  # 0절 1번이 정해진 뒤에만 기대대로
python -B -c "from core.calendars import store as s; c=s.CalendarSet(); print([c.refusal(f) for f in ('holidays_NYSE','holidays_KRX')])"   # [None, None]
```

어긋나면 서명 도구가 건드린 파일을 되돌립니다(도구는 실패 시 스스로 되돌림). 커밋은 소유자가 합니다.
