# 8BIT CURIOUS (8비트 잡학사전)

Instagram [@8bit_curious](https://www.instagram.com/8bit_curious/) 채널의 발행 저장소입니다.

- `videos/` 발행용 영상
- `captions/` 캡션
- `queue.json` 발행 대기열 (approved 가 true 이고 date 가 오늘 이전인 첫 항목을 1편 올림)
- `posted.json` 발행 결과 (번호별 릴스 주소)
- `publish.py`, `.github/workflows/publish.yml` 매일 07:17, 10:17, 13:17, 17:17, 21:17 (KST, +0~20분) 자동 발행, 같은 영상을 스토리에도(story.py, 실패해도 릴스는 그대로)
- `covers/epNNN.jpg` 릴스 커버(썸네일). 파일이 있으면 발행할 때 cover_url 로 같이 올림. 만들기: `tools/cover/`
