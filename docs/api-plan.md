# DevLab API 개발 계획

2026-12-24 · [전체 로드맵](proj-plan.md) · [Google 로그인 백엔드 상세 계획](backend/google-login-plan.md) · [Vue 로그인 연동](frontend/google-login-plan.md) · [Google 로그인 시퀀스](google-api-auth-sequence.drawio)

## 1. 먼저 구현할 사용자 흐름

1. 비로그인 사용자가 홈 또는 실습 주소에 접속하면 Vue가 내 정보를 확인하고 로그인 화면을 표시한다.
2. Google로 계속하기를 선택하면 Spring Security가 Google 인증을 시작한다. 별도 비밀번호 가입 화면은 만들지 않는다.
3. 백엔드가 인증 결과를 검증하고 서비스 계정을 조회한다. 가입 조건을 충족하면 첫 로그인 때 계정을 한 번만 자동 생성한다. 재로그인은 같은 계정으로 연결한다.
4. 이용 가능한 계정에 세션을 발급한다. Vue는 내 정보를 다시 조회하고 원래 요청한 내부 화면이나 대시보드로 이동한다.
5. 로그아웃하거나 세션이 만료되면 사용자별 화면 데이터를 비우고 다시 로그인을 안내한다. 서비스 로그아웃은 Google 계정 전체의 로그아웃과 분리한다.

**확정된 방향**은 Google 계정으로 서비스 접근을 관리한 뒤 다른 API를 하나씩 개발하는 것이다. 아래 세션 방식과 경로, 로그인 대상과 공개 자동 가입 외의 계정 정책은 구현 제안이다.

## 2. 접근 정책에서 정할 사항

| 결정할 사항 | 초기 제안 | 가능한 확장 |
| --- | --- | --- |
| 로그인 대상 | **모든 Google 계정 확정** | Gmail, Workspace, 외부 이메일 계정 포함 |
| 신규 가입 | **공개 자동 가입 확정** | 사전 등록과 관리자 승인 없이 첫 로그인 시 가입 |
| 계정 권한 | 일반 사용자 USER, 관리자 ADMIN. 신규 계정은 USER | 사용자 목록, 정지·해제 관리 화면 |
| 계정 상태 | ACTIVE와 SUSPENDED | 탈퇴, 복구, 보존 기간 |

로그인 성공과 서비스 접근 허가는 별도로 판정한다. 첫 로그인 사용자를 자동으로 관리자로 승격하지 않는다.

## 3. 공통 API와 세션 제안

| 요청 | 접근 범위 | 기대 결과 |
| --- | --- | --- |
| GET /oauth2/authorization/google | 공개 | Google 인증 화면으로 이동 |
| GET /login/oauth2/code/google | 인증 콜백 | 인증 검증 후 계정과 세션 처리 |
| GET /api/auth/me | 로그인 사용자 | 200과 본인의 표시 이름, 이메일, 역할. 세션 없음은 401 |
| GET /api/auth/csrf | 공개 | 상태 변경 요청용 CSRF 토큰 제공 |
| POST /api/auth/logout | 유효한 세션과 CSRF 토큰 | 세션 무효화 후 204 |
| /api/admin/** | 활성 관리자만 | 일반 사용자 403. 관리 API는 후속 범위 |
| 그 외 실습 API | 활성 사용자만 | 미인증 401, 권한 부족 403. 모의 조회에도 동일하게 적용 |

- 브라우저 기반 MVP에는 Spring Security OAuth2 Client의 OpenID Connect와 서버 세션을 제안한다. 로그인 범위는 openid, email, profile로 제한한다. Gmail 메일 읽기·발송은 범위 밖이다.
- 개발 중에는 Vue와 같은 출처에서 /api, /oauth2, /login/oauth2 요청을 백엔드로 전달한다. 브라우저 호스트를 통일하고 실제 콜백 URL과 Google 등록값을 일치시킨다.
- API 인증 실패는 로그인 HTML 대신 JSON으로 응답한다. Vue는 401과 403을 구분하고 로그인 실패·동의 취소 시 자동 재시도를 반복하지 않는다.
- 로그인 시 세션 ID를 갱신하고 세션 쿠키에 HttpOnly, 운영 환경에서 Secure를 적용한다. 로그인·로그아웃 후 CSRF 토큰을 다시 받는다. 세션 만료 후 이전 화면의 민감한 데이터를 지운다.
- 서버에서 매 요청마다 계정 활성 상태와 권한을 확인한다. 사용자별 데이터는 인증된 내부 ID로 제한한다. 정지 상태가 되면 기존 세션으로도 접근하지 못해야 한다.

### 3.1 공통 응답 규칙 확정 (2026-12-23)

- 성공 응답은 HTTP 상태와 API별 DTO로 표현한다. 공통 `ApiResponse<T>`로 감싸지 않는다. Vue는 내 정보의 `displayName`, `email`, `role`과 CSRF의 `headerName`, `token`을 각각 본문 최상위에서 읽는다. 두 응답에는 `Cache-Control: no-store`를 적용한다.
- 로그아웃 성공은 본문 없는 204다. Vue는 JSON 파싱을 생략하고 사용자 캐시를 비운다. OAuth2 로그인 시작과 콜백은 브라우저 리다이렉트로 처리한다.
- JSON API 오류는 실제 HTTP 4xx·5xx와 공통 `ErrorResponse(code, message, traceId)`를 반환한다. 클라이언트는 상태와 안정적인 오류 코드로 분기한다. 메시지는 사용자 안내용이며 추적 ID로 서버 로그를 찾는다. 예외 원문, 토큰, 개인정보는 포함하지 않는다.

| 상황 | HTTP | code | Vue 처리 |
| --- | --- | --- | --- |
| 인증 필요 | 401 | AUTH_REQUIRED | 사용자 캐시를 비우고 로그인 안내 |
| 권한 부족 또는 정지 | 403 | ACCESS_DENIED | 접근 거부 안내, 자동 로그인 반복 금지 |
| CSRF 누락 또는 불일치 | 403 | CSRF_INVALID | 토큰 갱신 후 사용자에게 재시도 안내, 자동 재전송 금지 |

## 4. 구현 순서와 담당

- [ ] **공통** — 로컬 콜백 URL을 정한다. Google 웹 클라이언트를 준비한다. 클라이언트 비밀값은 서버 환경에만 둔다.
- [ ] **DB** — Flyway로 users 테이블을 추가한다. 내부 PK와 별도로 issuer와 subject에 대소문자를 구분하는 복합 유일성 제약을 둔다. 검증한 이메일, 표시 이름, 역할, 상태, 생성·최근 로그인 시각을 관리한다. 이메일로 계정을 자동 병합하지 않는다. 로그인만을 위해 Google 토큰을 DB에 보관하지 않는다.
- [x] **Backend** — Google 로그인 성공·실패 처리, 중복 가입 방지, 내 정보 조회와 CSRF 토큰 발급을 구현했다.
- [x] **Backend** — 세션 로그아웃을 구현했다. 모의 인증에서 토큰 오류 403, 정상 로그아웃 204, 이후 내 정보 401을 검증했다.
- [ ] **Frontend** — [Vue 로그인 실습](frontend/google-login-plan.md)을 우선 진행한다. 기존 응답 상태를 기준으로 로그인, 세션 복원, 프로필, 로그아웃 및 라우트 보호를 연결한다.
- [ ] **Backend** — [백엔드 작업 순서](backend/google-login-plan.md)에 따라 공통 오류 처리와 보호 요청별 계정 재검증을 구현한다.
- [ ] **통합** — Vue 공통 오류 처리를 적용하고 실제 로그인부터 로그아웃까지 브라우저에서 검증한다. 이후 API마다 백엔드 구현 → 자동 테스트 → Vue 연동 → 브라우저 확인을 반복한다.

## 5. 후속 API로 넘어가는 조건

| 검증 상황 | 통과 기준 |
| --- | --- |
| 첫 로그인, 재로그인, 새로고침 | 같은 계정이 한 행으로 유지되고 본인 정보가 복원된다. |
| 동의 취소, 가입 불허 | 보호 화면이 열리지 않고 신규 계정이나 인증 세션이 남지 않는다. |
| 직접 API 호출, 권한 변경 | 무세션 401, 권한 부족 403, 정지 계정의 기존 세션 차단을 확인한다. |
| 계정 A에서 로그아웃 후 B 로그인 | 이전 세션은 무효이며 B에게 A의 정보가 보이지 않는다. |
| 브라우저·빌드 | Vue 빌드와 Gradle 테스트가 통과하고 실제 로그인부터 로그아웃까지 동작한다. |

위 조건을 충족한 뒤 [Nexon 실습](nexon-plan.md) 등 한 가지를 선택한다. 서비스 사용자 인증은 재사용한다. Nexon 제공자 키, Calendar·Drive 권한 동의 등 외부 서비스별 인증은 해당 기능 도입 시 따로 구현한다.

설계 참고 자료는 [Google OpenID Connect](https://developers.google.com/identity/openid-connect/openid-connect), [Spring Security OAuth2 Login](https://docs.spring.io/spring-security/reference/servlet/oauth2/login/core.html), [세션 관리](https://docs.spring.io/spring-security/reference/servlet/authentication/session-management.html), [CSRF](https://docs.spring.io/spring-security/reference/servlet/exploits/csrf.html)다.

## 6. 이전 검토에서 확인한 사항

대시보드 MVP에서 Vue 빌드와 Gradle 기동 테스트 1건이 통과했다. 카탈로그 검색 결과는 전체 6건, Nexon 1건, 불일치 0건이었다. 기존 백엔드는 시작 클래스만 있으며 미구현 조회 경로의 401은 기본 인증 필터의 결과다. 계정 기능 완료의 증거로 사용하지 않는다.

실데이터 도입 시 App.vue의 호출 행 키를 URL에서 고유 호출 ID로 교체한다. ServiceIcon.vue의 미등록 서비스에는 기본 아이콘을 사용한다. 샘플 통계와 운영 데이터를 구분한다.

완료 검증은 프론트엔드에서 `npm run build`, 백엔드에서 `./gradlew clean build`, 각 저장소에서 `git diff --check`로 진행한다. 메인 에이전트가 브라우저 검증과 담당별 결과를 취합해 진행 상태를 기록한다.
