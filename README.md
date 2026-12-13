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
| 체크 | 루틴 달성률, 수익 현황(전체 누적·이번 달·항목별), 확인이 필요한 대기 항목 |

채널 카드를 누르면 상세 요약이 바텀시트로 열립니다.

## 수익 집계 기준

수익은 **피클을 통해 들어온 현금·포인트·상품권·리워드를 모두** 합산합니다. 원본은
`revenue_dashboard/revenue_log.json`의 `income.items`(항목 원장)이고, `update_status.py`가
이를 읽어 상단 카드와 체크 탭을 만듭니다. 여기에 **방문을 마친 식당 체험단의 식사권 금액**을
`experiences.items`(식비 원장)에서 더해 `식비`로 따로 표시합니다.

- `kind`: `cash`(현금·플랫폼) · `point`(포인트) · `voucher`(상품권) · `usage`(현금화 불가한 사용 전용 포인트)
- `status`: `paid`(지급완료) · `confirmed`(확정) · `expected`(예정) · `review`(검수 대기) · `unverified`(미확인 — 합계 제외)
- `period`: `YYYY-MM`(그 달의 수익) 또는 `all`(월 구분 없이 쌓인 보유 잔액)
- `live`: `npay`·`momoyeo`·`lifezip`·`survey`·`survey_voucher` — 해당 액션 `notes.md`의 최신 회차에서 잔액을 다시 읽어 매시간 갱신
- 상단 "이번달 수익"은 `period`가 이번 달인 항목의 합, 부제의 "누적"은 `paid`+`confirmed`+`expected`+`review` 전체 합입니다.
- 포인트는 1P=1원으로 환산합니다. 네이버페이로 지급되는 항목(클립 리워드·라이프집 참가상 등)은
  지급이 확인되면 네이버페이 잔액 항목과 겹치지 않게 원장에서 중복을 정리합니다.

### 식비(식당 체험단)

`experiences.items`는 방문을 마친 식당 체험단만 담습니다(`status: visited`).

- `date`·`platform`·`name`·`benefit`(원)·`detail`(제공 내역)·`basis`(방문·리뷰 근거)
- 방문 전·예정·미방문·취소 건은 넣지 않습니다. 같은 캠페인에서 따로 받은 포인트 리워드는 `income` 쪽에만 둡니다.
- 금액이 원 단위로 공지되지 않은 메뉴형 체험권은 방문 때 확인한 메뉴 정가로 환산하고 `basis`에 근거를 적습니다.
- 홈 하단 스트립과 체크 탭 수익 요약에 `식비: N원`(누적)과 이번 달 금액을 함께 표시하고,
  상단 "이번달 수익"·"누적"에도 포함됩니다.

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
- `revenue_dashboard/revenue_log.json` — 플랫폼별 수익 현황, `income` 항목 원장, `experiences` 식비 원장

## 공개 저장소 주의

이 저장소는 공개입니다. HTML·JS·`status.json`에는 메일 주소, 전화번호, 주소,
가족 실명, 계정 로그인 ID, URL, 게시물 번호를 넣지 않습니다. 계정 ID는 저장소에
올라가지 않는 로컬 파일 `.private_ids`에 두고, 생성 마지막 단계에서 한 번 더 지웁니다.
