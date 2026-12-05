# FIRAM 개인 작업공간 활성화

작업공간 추가는 기존 공개 기능을 로그인으로 막지 않습니다. 세 환경변수가 준비되지 않으면 작업공간만 준비 중으로 표시합니다. 테스트 계정·비밀번호는 운영에 배포하지 않습니다.

## 운영 계정 연결

1. 운영팀이 관리하는 Google Cloud 프로젝트에서 Google Auth Platform 설정을 완료하고 OAuth 클라이언트(웹 애플리케이션)를 만듭니다. 테스트 단계라면 사용할 팀원 계정을 테스트 사용자로 추가합니다.
2. 승인된 리디렉션 URI: **`https://tamago-strategy-lab.onrender.com/workspace/google/callback`**. 다른 주소로 복제한 경우 그 Render 주소로 변경합니다. 일반적인 Google 로그인이며 Google Drive 등의 액세스는 요청하지 않습니다.
3. PostgreSQL을 준비하고 기존 FIRAM Web Service의 **Environment**에 아래 값을 설정합니다. 동일한 Render 워크스페이스의 DB라면 제공된 내부 연결 URL을 쓸 수 있습니다. 외부 DB는 제공자가 요구하는 TLS 옵션이 적용된 전용 DB 연결 문자열을 사용하세요. DB 계정은 이 앱용으로 분리하고 테이블·인덱스 생성 권한을 부여합니다.

| 환경변수 | 넣을 값 |
|---|---|
| `GOOGLE_CLIENT_ID` | 웹 OAuth 클라이언트 ID |
| `GOOGLE_CLIENT_SECRET` | 웹 OAuth 클라이언트 보안 비밀번호 |
| `FIRAM_DATABASE_URL` | 계정·데이터 저장용 PostgreSQL 연결 주소 |

Render에서 저장 후 다시 배포합니다. 비밀값은 GitHub·채팅·보고서에는 넣지 않습니다. 무료 Render 웹 서버의 로컬 파일시스템은 재시작 시 데이터가 사라질 수 있어 SQLite 파일을 운영 저장소로 사용하지 않습니다. Render 무료 PostgreSQL도 생성 30일 뒤 만료하므로 장기 저장을 전제로 선택하지 마세요.

## 확인 순서

- 로그인하지 않고 홈·기업검색·주식·분석·리포트·가이드를 열 수 있는지 확인합니다.
- ‘내 작업공간’에서 Google 로그인 후 진행 항목, 공시 분석, CSV 분석, 국내 관심종목을 저장합니다. 기존 메뉴로 나갔다가 돌아와도 로그인은 유지됩니다. 별도 로그아웃 버튼을 눌렀을 때만 세션을 종료합니다.
- 다른 Google 계정으로 들어왔을 때 최초 계정의 항목, 저장한 분석 및 관심종목이 보이지 않는지 확인합니다.
- CSV 원본과 API 키는 개인 DB에 저장하지 않습니다. 최근 공시 카드는 기존에 수집한 OpenDART 공시에서 관심종목의 주요 공시만 추립니다. 모든 거래소·종목 공시를 실시간으로 포괄하지 않습니다.
- 실제 외부 공개 전 비밀정보 업로드 안내, 계정 데이터 관리·삭제 정책, 주기적 백업과 로드/한도 설정을 운영팀이 검토하세요.

공식 참고: [Google OpenID Connect](https://developers.google.com/identity/openid-connect/openid-connect?hl=ko), [Render 무료 서비스 제한](https://render.com/docs/free).
