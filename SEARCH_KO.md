# 피램 검색엔진 등록

- 실제 배포 후 `/robots.txt`, `/sitemap.xml`, `/firam-icon.svg`가 응답하는지 확인합니다. Render가 제공하는 `RENDER_EXTERNAL_HOSTNAME`으로 해당 배포의 대표 URL을 정하므로 복제 사이트도 원본 도메인을 가리키지 않습니다.
- Google Search Console에서 기존 HTTPS 주소를 **URL 접두어** 속성으로 추가하고 **HTML 태그**를 선택합니다. 태그의 `content` 값만 Render 환경변수 `GOOGLE_SITE_VERIFICATION`에 입력하고 저장·재배포합니다. 소유 확인 후 **Sitemaps**에 `sitemap.xml`을 제출하고, 홈 URL을 검사해 색인 생성을 요청합니다.
- 네이버 서치어드바이저 **웹마스터 도구 → 사이트 등록**에서 주소를 추가하고 **HTML 태그**를 선택합니다. `content` 값만 Render 환경변수 `NAVER_SITE_VERIFICATION`에 입력하고 저장·재배포합니다. 소유 확인 후 **요청 → 사이트맵 제출** 및 **웹 페이지 수집**을 사용합니다.
- 소유 확인용 값은 서비스에서 발급받은 공개 HTML 태그 값입니다. 계정 비밀번호나 재무 API 키는 필요하지 않습니다.
- 제출은 검색 노출이나 순위를 보장하지 않습니다. 브랜드 단독어와 함께 **피램 기업 분석**, **FIRAM 기업 재무**를 확인합니다.

공식 안내: [Google Search Console](https://developers.google.com/search/docs/crawling-indexing/ask-google-to-recrawl), [네이버 서치어드바이저](https://searchadvisor.naver.com/start).
