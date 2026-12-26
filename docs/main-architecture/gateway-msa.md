# DevLab Gateway 기반 MSA 설계

**상태** 2026-12-26 설계안 · 구현 전<br>
**범위** 기존 Google 로그인 이전, 계정 서비스 분리, 첫 독립 서비스인 카카오 장소 검색 연결

브라우저가 호출하는 모든 백엔드 API의 진입점을 Gateway로 통일한다. Gateway는 로그인 세션을 관리하고 요청 경로와 HTTP 메서드별 접근 권한을 판단한다. 계정 서비스는 계정 상태와 역할을 관리하고, 업무 서비스는 자신의 데이터와 업무 규칙을 책임진다.

![Gateway 기반 서비스 구성도](../backend/img/gateway-msa.svg)

## 1. 배포 단위와 소유권

| 저장소 | 로컬 포트 | 책임 | 보유 데이터와 비밀값 |
| --- | --- | --- | --- |
| `my-web-service` | — | 서브모듈 버전, Compose 네트워크, API 계약, 통합 테스트 | 환경 변수 이름과 예제만 관리 |
| `front-main` | 5173 | Vue Router, Pinia, 프로필과 오류 UI | 화면에 필요한 사용자 정보만 메모리에 보관 |
| `backend-api-gateway` 신규 | 8080 | Google OIDC, 서버 세션, CSRF, 경로별 인가, 라우팅, 요청 ID | Google 클라이언트 설정, 서버 세션, 내부 호출용 인증서 |
| `backend-main-module` 재사용 | 8081 | 가입, 재로그인, 계정 정지·역할 조회, 중복 가입 처리 | MySQL users, Flyway, DB 접속 정보 |
| `backend-place-module` 신규 | 8082 | 검색어 검증, 카카오 로컬 호출, 응답 변환과 장애 처리 | 카카오 REST API 키. 첫 조회 기능은 DB 없이 시작 |

8081과 8082는 내부 수신 포트다. Compose에서는 Gateway만 호스트에 공개하고 계정·장소 서비스는 내부 DNS 이름으로 호출한다. 서버를 IDE에서 각각 실행할 때는 내부 포트를 루프백에 바인딩한다. 운영에서는 같은 출처의 HTTPS 진입점이 정적 파일은 Vue로, API와 인증 경로는 Gateway로 전달한다.

**기술 선택.** 기존 Servlet 기반 SecurityFilterChain과 필터를 재사용하기 위해 Spring Cloud Gateway Server Web MVC를 택한다. 현재 Spring Boot 4.1.3 기준으로 Spring Cloud 2025.1.2 이상 2025.1.x BOM과 `spring-cloud-starter-gateway-server-webmvc` 조합을 우선 검증한다. 초기에는 고정된 서비스 주소를 설정으로 주입한다.

**확장 기준.** 장소 검색과 주소 조회처럼 API 키, 호출 제한, 장애 범위를 공유하는 기능은 한 서비스에 둔다. 향후 Calendar나 Drive는 실제 기능, 추가 동의 범위와 토큰 보관 책임을 먼저 결정한다. Google 로그인에 사용한 권한만으로 사용자 파일이나 일정에 접근할 수 있다고 가정하지 않는다.

### 후속 서비스 경계

[국내 API 로드맵](proj-plan.md)에 따라 카카오 로그인은 기존 Gateway와 계정 서비스에 추가한다. 주문·결제와 알림은 각각 독립된 책임으로 둔다. 결제 결과를 알림 서비스가 받아 처리하고, 알림 실패로 결제 상태를 되돌리지 않는다. 결제사 웹훅은 별도 수신 경로와 발신자 검증 계약을 확정한 뒤에만 허용한다.

## 2. 외부 계약과 인가 정책

Vue가 호출하는 기존 URL과 [공통 응답 형식](../backend/api-plan.md)을 유지한다. Gateway에서 정확한 메서드와 경로를 허용 목록으로 관리한다. 라우트가 등록되지 않은 경로와 내부 전용 주소는 외부로 전달하지 않는다.

| 요청 | Gateway 판단 | 처리 위치 |
| --- | --- | --- |
| GET `/oauth2/authorization/google` | 공개 | Google 로그인 시작 |
| GET `/login/oauth2/code/google` | 저장한 인증 요청과 콜백 검증 | 인증 코드 교환 후 계정 서비스 호출 |
| GET `/api/auth/csrf` | 공개 | Gateway가 토큰과 헤더 이름 반환 |
| GET `/api/auth/me` | 활성 계정, 역할 일치 | 재검증 결과에서 displayName, email, role만 반환 |
| POST `/api/auth/logout` | CSRF 검증 후 세션 확인 | 계정 서비스 호출 없이 세션 무효화, 쿠키 삭제, 204 |
| GET `/api/places?query=…` | 활성 USER 또는 ADMIN | 장소 서비스에만 전달 |
| `/api/admin/**` | 향후 명시적으로 등록한 메서드에 ADMIN 필수 | 현재 관리 API는 미구현. 경로 전체를 프록시하지 않음 |
| `/internal/**`, 관리용 엔드포인트, 그 외 | 기본 거부 | 내부 호출 0회 |

미인증 보호 요청은 401, 인증됐지만 필요한 역할이 없으면 403을 반환한다. 공개 API의 오류는 JSON으로, Google 로그인 성공·실패는 브라우저 리디렉션으로 처리한다. 화면의 메뉴 표시 여부와 관계없이 서버에서 검사한다.

## 3. 요청 흐름

### Google 로그인

1. 사용자가 로그인 버튼을 누르면 브라우저가 Gateway의 로그인 시작 URL로 이동한다. Gateway가 인증 요청과 state를 세션에 저장하고 Google 계정 선택 화면으로 보낸다.
2. Google이 브라우저를 기존 콜백 `http://localhost:5173/login/oauth2/code/google`로 돌려보낸다. Vite가 이를 Gateway로 전달한다. Gateway의 Spring Security가 state, 인증 코드 교환, ID 토큰 검증을 처리한다.
3. Gateway는 Google 제공자와 검증된 이메일을 확인하고 서버가 확인한 issuer, subject, email, displayName만 계정 서비스에 보낸다. 가입 역할은 계정 서비스가 USER로 결정한다.
4. 계정 서비스가 기존 `(issuer, subject)` 고유 키와 트랜잭션으로 가입 또는 갱신한다. 활성 계정만 로그인에 성공한다. 동의 취소, 정지, 계정 확인 실패는 각각 기존 로그인 오류 화면으로 돌아간다.
5. Gateway가 로그인 성공 시 세션 ID를 갱신하고 내부 사용자 ID와 로그인 당시 역할을 인증 정보에 연결한다. Vue는 루트로 복귀하여 `/api/auth/me`로 프로필을 복원한다.

### 보호 API 호출

1. Gateway가 요청 ID를 발급하고 세션에서 인증 정보를 읽는다. 세션이 없으면 여기서 중단한다.
2. Gateway가 내부 사용자 ID로 계정 서비스를 한 번 호출한다. 계정 상태와 현재 역할을 로그인 당시 역할과 비교한다. 초기에는 계정 결과를 요청 간에 캐시하지 않는다.
3. 경로와 메서드의 권한을 확인한다. 내 정보 조회는 검증 결과를 그대로 사용한다. 장소 검색 요청은 통과한 경우에만 고정된 내부 경로로 전달한다.
4. 장소 서비스가 입력값과 업무 규칙을 검증한다. 향후 개인 조회 기록 같은 기능이 생기면 인증된 사용자 ID를 기준으로 데이터 소유권도 확인한다.
5. Gateway가 응답을 반환한다. 오류의 `traceId`와 `X-Trace-Id`를 일치시키고 내부 로그에 동일한 요청 ID를 남긴다. 인증 코드, 쿠키, 토큰과 프로필 본문은 기록하지 않는다.

### 내부 API 초안

| 호출 | 입력 | 성공 | 실패 |
| --- | --- | --- | --- |
| Gateway → 계정 서비스 POST `/internal/v1/accounts/login` | 검증된 issuer, subject, email, displayName | 200, userId와 role | 정지 403, 저장소 장애 503 |
| Gateway → 계정 서비스 GET `/internal/v1/accounts/{userId}` | 세션에서 얻은 내부 ID | 200, status, role, displayName, email | 계정 없음 404, 조회 불가 503 |
| Gateway → 장소 서비스 GET `/internal/v1/places` | query 쿼리, 요청 ID | 200, [장소 목록](../backend/place-plan.md) | 입력 400, 결과 없음 200, 제공자 오류 429·502·504 |

사용자 상태를 확인할 때 받은 이메일과 이름은 장소 서비스에 전달하지 않는다. 초기 장소 검색은 사용자별 저장 데이터가 없어 사용자 ID도 필요하지 않다.

## 4. 신뢰 경계와 장애 처리

- **브라우저 ↔ Gateway** — 세션 쿠키는 HttpOnly, SameSite=Lax, Path=/를 사용하고 운영 HTTPS에서는 Secure를 적용한다. 상태 변경 요청은 CSRF 검증을 유지한다. 로그인과 로그아웃 뒤에 사용할 토큰은 Gateway에서 받는다.
- **Gateway ↔ 내부 서비스** — 내부 TLS에서 양쪽 인증서를 검증하는 mTLS를 사용한다. 각 서비스는 신뢰하는 인증기관과 허용된 Gateway의 서비스 신원을 모두 확인한다. 직접 접근, 인증서 누락, 다른 서비스의 인증서는 거부한다. 서비스별 키와 인증서는 배포 시 제공한다.
- **전달 헤더** — 외부에서 받은 사용자 ID, 역할, Authorization, Cookie 및 프록시 관련 헤더를 내부로 그대로 전달하지 않는다. Gateway가 브라우저 인증 처리 후 필요한 헤더만 새로 구성한다. 내부 응답의 Set-Cookie도 외부로 전달하지 않는다. 향후 사용자별 API는 검증된 호출자에 한해 Gateway가 설정한 내부 ID를 사용한다.
- **상태 보관** — 첫 단계는 Gateway 한 대와 서버 메모리 세션으로 운영한다. 재시작하면 재로그인이 필요하다. 두 대 이상으로 확장하기 전에 Spring Session과 Redis로 세션을 공유하고 로그인 콜백과 로그아웃을 교차 인스턴스에서 검증한다. 다른 서비스에 세션 저장소 접근 권한을 주지 않는다.

| 상황 | 브라우저 결과 | 세션과 내부 호출 |
| --- | --- | --- |
| 미인증 보호 요청 | 401 AUTH_REQUIRED | 계정·업무 서비스 호출 없음 |
| 정지 또는 삭제 | 403 ACCESS_DENIED | 세션 해제, 다음 보호 요청은 401 |
| DB 역할 변경 | 401 AUTH_REQUIRED | 세션 해제 후 재로그인 |
| 활성 USER의 관리자 요청 | 403 ACCESS_DENIED | 세션 유지 |
| 로그아웃 CSRF 실패 | 403 CSRF_INVALID | 세션 유지, 자동 재전송 금지 |
| 계정 서비스 시간 초과·장애 | 503 ACCOUNT_UNAVAILABLE 제안 | 기존 세션 보존, 업무 요청 차단. 로그아웃은 계속 허용 |
| 장소 서비스 응답 지연 | 504 PROVIDER_TIMEOUT 제안 | 로그인·내 정보·로그아웃 영향 없음 |

계정 조회가 모든 보호 요청에 추가되므로 지연과 장애 의존성이 늘어난다. 계정 확인과 장소 서비스 호출은 연결 풀과 동시 요청 한도를 분리한다. 초기 시간 예산은 계정 조회 1초, 장소 검색 전체 조회 5초, Gateway 전체 8초, 기존 Axios 10초로 잡고 부하 테스트 후 조정한다. 경로별 타임아웃을 적용하며 계정 장애 시 기존 역할로 통과시키지 않는다. 위 신규 오류 코드는 백엔드와 Vue 타입 가드에 함께 추가해야 한다.

## 5. 무중단을 전제하지 않는 이전 계획

| 순서 | 작업 | 다음 단계 진입 기준 |
| --- | --- | --- |
| 1. 계정 계약 | 기존 서버에 내부 계정 API를 추가한다. 가능하면 기존 인증 경로를 유지한 채 별도 개발 환경에서 검증한다. | 동시 가입 한 행, 정지 계정 거절, 비인가 내부 호출 거절 |
| 2. Gateway 구축 | 새 모듈에 Google 로그인, SecurityConfig, 인증 성공·실패 처리, CSRF, 로그아웃, TraceIdFilter를 옮긴다. SessionUserValidator의 DB 조회를 계정 클라이언트로 교체한다. | 로그인, 내 정보, 역할 변경, 정지, 계정 장애, 로그아웃 자동 테스트 통과 |
| 3. 진입점 전환 | 기존 서버를 8081로 옮기고 Gateway에 8080을 할당한다. Vite의 기존 URL을 유지한다. 전환 시 기존 세션은 재로그인 처리한다. | 계정 전환, 콜백, 새로고침, 401·403·503 확인. 실패하면 기존 서버를 8080으로 복귀 |
| 4. 기존 경로 정리 | 계정 서버의 외부 로그인·세션 코드를 제거하고 내부 API만 허용한다. | 브라우저의 직접 호출과 위조 헤더가 거절되고 계정 DB 접근 주체가 하나로 제한됨 |
| 5. 장소 서비스 연결 | [모의 장소 검색](../backend/place-plan.md)부터 독립 배포하고 Gateway에 조회 경로만 등록한다. | 미인증·정지 요청의 장소 서비스 호출 0회, 장소 서비스 중단 중 로그인 정상, 요청 ID 일치 |

첫 구현은 **계정 서비스 내부 API 계약과 테스트**다. Gateway의 사용자 검증 로직을 옮기기 전에 기존 로그인 동작을 기준으로 성공과 실패 응답을 고정한다.

## 근거 자료

- [Spring Cloud 릴리스와 Spring Boot 호환 범위](https://spring.io/projects/spring-cloud/)
- [Gateway Server Web MVC와 Servlet 지원](https://docs.spring.io/spring-cloud-gateway/reference/spring-cloud-gateway-server-webmvc/starter.html)
- [Spring Security의 HTTP 요청 인가](https://docs.spring.io/spring-security/reference/servlet/authorization/authorize-http-requests.html)
- [OWASP 마이크로서비스 보안 지침](https://cheatsheetseries.owasp.org/cheatsheets/Microservices_Security_Cheat_Sheet.html)
