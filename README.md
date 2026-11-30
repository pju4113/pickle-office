# 인천바람 비서실

매일 돌아가는 자동 작업의 현황을 한 화면에서 보는 모바일 웹 대시보드입니다.
아이폰 Safari에서 열고 **홈 화면에 추가**하면 앱처럼 전체 화면으로 열립니다.

- 배포: <https://pju4113.github.io/pickle-office/>
- 구성: `index.html` · `style.css` · `app.js` · `status.json` · `assets/`

## 화면

| 탭 | 내용 |
| --- | --- |
| 홈 | 오늘의 인사 한 줄, 4칸 요약(가동 채널·오늘 완료·예약·대기·이번달 수익), 채널 카드 6장 |
| 일정 | 오늘 슬롯 타임라인(완료·예정·건너뜀)과 다가오는 마감 |
| 체크 | 루틴 달성률, 플랫폼별 수익, 확인이 필요한 대기 항목 |

채널 카드를 누르면 상세 요약이 바텀시트로 열립니다.

## 데이터 갱신

`update_status.py`가 워크스페이스의 실제 파일을 읽어 `status.json`을 만들고,
내용이 바뀌면 `status.json`만 커밋·푸시합니다.

```bash
python3 update_status.py          # 생성 + 변경 시 커밋·푸시
python3 update_status.py --no-push  # 생성만
```

읽는 파일

- `scheduled-actions/*/action.md` — 일정·제목·일시정지 여부
- `scheduled-actions/*/meta.json` — 마지막 실행·다음 실행 시각
- `scheduled-actions/*/notes.md` — 작업별 최신 건수·진행률·마감일
- `scheduled-actions/*/runs/` — 오늘 실행 횟수
- `revenue_dashboard/revenue_log.json` — 플랫폼별 수익 현황

## 공개 저장소 주의

이 저장소는 공개입니다. HTML·JS·`status.json`에는 메일 주소, 전화번호, 주소,
가족 실명, 계정 로그인 ID, URL, 게시물 번호를 넣지 않습니다. 계정 ID는 저장소에
올라가지 않는 로컬 파일 `.private_ids`에 두고, 생성 마지막 단계에서 한 번 더 지웁니다.
