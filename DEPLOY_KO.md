# TAMAGO 공개 베타 배포

1. ZIP을 풀고 이 폴더의 파일들을 GitHub의 새 private 저장소 최상위에 업로드합니다. API 키 파일은 업로드하지 마세요.
2. https://dashboard.render.com/ 에 GitHub 계정으로 로그인 → New → Web Service → 저장소 선택.
3. 이름 지정, Runtime Python 3, Free (테스트용), Root Directory 비움.
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `gunicorn app:application --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 180`
   - Health Check Path: `/healthz`
4. Environment Variables에 `DART_API_KEY` (https://opendart.fss.or.kr/), `SEC_CONTACT_EMAIL` (본인의 유효 연락 이메일), 선택적으로 `FRED_API_KEY` (https://fred.stlouisfed.org/docs/api/api_key.html) 설정. 값은 비밀 설정에만 저장. OPENAI_API_KEY 불필요.
5. Deploy → Logs에서 성공 확인 → Render가 실제 발급한 HTTPS URL 확인. /healthz는 {"ok":true}를 반환합니다. 다른 기기에서 URL을 열어 기업 검색을 테스트합니다.
6. 삼성전자 005930 (연결, 최근 공시가 완료된 1~2년) 및 Apple AAPL (동일)부터 시험하고 공시 원문과 대조합니다. 오래된 기업은 과거 명칭 검색 또는 DART/CIK 고유번호 사용. 데이터가 없으면 결측 표시. 상장폐지 여부/원인은 별도 검증 필요.
7. 실제 전략 추천은 13개 지표와 전략 및 근거를 검토·입력하고, 다음 분기 성과가 확인된 연속 사례를 최소 K개 확보한 후 분석 연결. 재무 조회만으로 추천이 자동 완료되지는 않습니다.

## 공개 베타 제한
- 단일 Gunicorn worker에서 API 호출 간격 제한, 전체 공시 미캐시 요청 100회/시간, 재무 조회 12회/시간, 동시 외부 조회 2건, 응답 캐시 30분(최대 32건)을 적용. 서버 재시작 시 초기화; 사용자별 인증/할당량은 미구현. 사용량에 맞춰 검토. 국내 1회 최대 6년, 미국 16년. 무료 서버 대기/리소스 제한 및 공식 API 오류 가능. 
- 생성형 AI 호출 비활성화. 원본 코드, 키 파일은 웹 제공 대상이 아님. 데이터 제공기관별 상업적 사용/재배포 조건 확인. 비공개 재무정보 입력 금지. 사용자 계정, 영구 저장, 기업 데이터 분리, 운영 모니터링은 향후 개발.
- 원래 V2의 공시 변환 로직 유지: 국내 2015년 이후 정형 공시, 12월 결산, 미국 US-GAAP USD 10-K/Q 중심. 누적 현금흐름 등 차감, 결측 유지. 출처와 계정 매칭 검증 필요. 과거 수정 공시 반영 가능.
- 테스트: 로컬 WSGI 요청/응답, 합성 데이터 분석, 모의 검색 및 캐시, 출처 외부 요청 차단, 제한 처리, DART/SEC 모의 공시 변환. 실제 Render 배포/Gunicorn 설치/실시간 외부 API 수신은 미검증.

문제 해결: Python 실행 오류는 Render Logs 확인. 403 외부 API는 API 키, SEC 연락 이메일 및 IP 정책 확인. 429는 조회량 제한. 오래된 기업의 정형 데이터가 없으면 원문 수동 검토. 무료 인스턴스에서 조회가 오래 걸리면 기간을 줄이세요. GitHub에 키를 올렸다면 삭제만으로 부족하므로 키를 폐기·재발급합니다.
