# Google 로그인과 서비스 접근 관리 개발 계획

2026-12-23 · 구현 중 · 작업 브랜치 `feature/google-login`

[전체 로드맵](../main-architecture/proj-plan.md) · [프론트·백엔드 공통 API 계약](api-plan.md) · [실행 환경](../../README.md)

## 1. 목표와 결정할 사항

첫 시연에서 사용자는 Google로 로그인하고, 새로고침 후에도 자신의 프로필을 확인하고, 로그아웃 후에는 보호된 API를 사용할 수 없어야 한다. 다음 실습부터는 동일한 세션과 내부 사용자 ID로 접근을 제어한다.

Vue 3, Spring Boot 4.1.3, Java 21, MySQL 8.4를 사용한다. 로그인, 내 정보 조회, CSRF 발급 및 로그아웃을 구현했다. 다음 작업은 [Vue 로그인 연동](../frontend/google-login-plan.md)이다.

| 구현 전 결정 | 개발용 제안 | 확인할 점 |
| --- | --- | --- |
| 허용 계정 | **모든 Google 계정 확정** | 이메일 도메인 제한 없이 Gmail, Workspace, 외부 이메일 계정 포함 |
| 최초 가입 | **공개 자동 가입 확정** | 첫 로그인 때 자동 등록하며 기본 권한은 USER로 제안 |
| 재로그인 | 기존 계정 상태를 다시 확인 | 정지 시 다음 보호 요청부터 차단 |
| 세션 | 단일 서버 세션, 무활동 30분 만료 | 재시작 시 재로그인 허용 여부 |
| 관리자 | 최초 가입자를 자동 승격하지 않음 | 운영자 지정은 별도 절차로 분리 |

서비스는 이메일 사전 등록이나 관리자 승인을 요구하지 않는다. Google 테스트 사용자 설정은 별개다. Gmail 메일 읽기·발송, Calendar·Drive 권한, 자체 비밀번호, 관리자 화면은 이번 범위에서 제외한다.

## 2. 요청 흐름과 경계

1. Vue가 `GET /api/auth/me`를 호출한다. 401이면 보호 화면을 렌더링하지 않고 로그인 페이지를 표시한다.
2. 로그인 버튼은 브라우저 전체를 `/oauth2/authorization/google`로 이동시킨다. Spring Security가 인증 요청 상태를 임시 세션에 저장하고 Google로 리다이렉트한다.
3. Google이 등록된 콜백으로 돌아오면 Spring Security가 인증 요청과 응답을 대조하고 서버에서 코드를 교환한다. 표준 OIDC 검증을 유지해 서명, 발급자, 대상, 만료 및 nonce를 확인한다. Vue에서 받은 이메일을 로그인 근거로 사용하지 않는다.
4. 검증된 사용자 정보로 허용 정책을 평가한다. 허용된 경우에만 사용자 등록 또는 갱신 트랜잭션을 실행한다. DB 오류와 거절은 인증 실패로 처리한다.
5. 성공하면 세션 ID를 갱신하고 인증 정보를 저장한다. 고정된 프론트 경로로 이동하고 Vue가 내 정보와 CSRF 토큰을 다시 조회한다. 원래 화면 복귀는 허용된 내부 라우트에 한정한다.
6. 보호 API마다 현재 계정의 상태와 권한을 확인한다. 로그아웃 시 세션을 무효화하고 쿠키를 지운다. 브라우저의 Google 계정 로그인 상태는 유지한다.

## 3. 단계별 구현

### 3.1 Google Cloud와 개발 환경

- [ ] 개발용 Google Cloud 프로젝트에서 앱 이름, 외부(External) 대상 사용자 유형, 동의 화면과 필요한 테스트 사용자를 설정한다. OAuth 클라이언트 유형은 웹 애플리케이션으로 둔다.
- [ ] 로컬 브라우저 주소를 `http://localhost:5173`으로 통일한다. Google에 `http://localhost:5173/login/oauth2/code/google`을 승인된 리디렉션 URI로 등록한다. 포트·경로·끝 슬래시까지 일치시킨다.
- [ ] [Vite 설정](../../front-main/vite.config.ts)에 기존 `/api`와 함께 `/oauth2`, `/login/oauth2`를 프록시한다. 세 경로 모두 내부 서버 `http://127.0.0.1:8080`으로 보낸다. 프론트의 `/login` 화면은 Vue가 처리한다.
- [ ] [Gradle 설정](../../backend-auth-module/build.gradle)에 `org.springframework.boot:spring-boot-starter-security-oauth2-client`를 추가한다. 버전은 Boot 의존성 관리에 맡긴다.
- [ ] 등록 ID는 `google`, 범위는 `openid email profile`로 제한한다. 아래 환경변수 이름만 .env.example에 남기고 실제 값은 로컬 비공개 설정 또는 배포 환경에 넣는다.

| 서버 설정 이름 제안 | 용도 |
| --- | --- |
| GOOGLE_CLIENT_ID | Google 웹 클라이언트 ID |
| GOOGLE_CLIENT_SECRET | 인증 코드 교환에 사용하는 서버 전용 비밀값 |
| GOOGLE_REDIRECT_URI | 브라우저가 접근하는 외부 콜백 URL |

실제 로그인 프로필은 필수 설정 누락 시 변수 이름만 알려 주고 시작을 중단한다. 테스트는 별도 모의 등록 정보로 실행해 실제 키나 Google 네트워크에 의존하지 않는다. 운영은 HTTPS 주소와 별도 클라이언트를 사용한다.

### 3.2 사용자 테이블과 동시 가입 처리

[현재 설정](../../backend-auth-module/src/main/resources/application.yaml)의 Flyway와 Hibernate validate를 유지한다. 구현 직전에 마이그레이션 버전을 확인해 비어 있다면 `src/main/resources/db/migration/V1__create_users.sql`을 작성한다.

| users 컬럼 | MySQL 타입 제안 | 저장 규칙 |
| --- | --- | --- |
| id | BIGINT | 자동 증가 PK. 이후 이력의 소유자 키 |
| issuer, subject | 각각 VARCHAR(255) | 검증된 iss와 sub. ASCII 대소문자 구분, NOT NULL, 복합 UNIQUE |
| email | VARCHAR(320) | 검증된 현재 이메일. 변경 가능하며 계정 병합 기준으로 사용하지 않음 |
| display_name | VARCHAR(120) | 이름이 없으면 화면에서 기본 표시명 사용 |
| role | VARCHAR(20) | USER 기본값, ADMIN은 별도 부여 |
| status | VARCHAR(20) | ACTIVE 기본값, SUSPENDED 접근 거부 |
| created_at, updated_at, last_login_at | DATETIME(6) | UTC 기준으로 기록하고 화면에서 변환 |

- [ ] 외부 통신을 끝낸 후 짧은 트랜잭션에서 발급자와 subject로 계정을 찾는다. 같은 Google 계정의 발급자 표현이 달라지지 않도록 검증된 공급자 설정값으로 일관되게 매핑한다.
- [ ] 기존 사용자는 허용 여부와 정지 상태를 확인한 뒤 프로필과 마지막 로그인 시각만 갱신한다. 로그인할 때 역할과 상태를 초기화하지 않는다.
- [ ] 첫 요청 두 개가 겹치면 복합 유일성 제약으로 중복을 막는다. 해당 키 충돌일 때만 실패한 트랜잭션을 종료하고 새 트랜잭션에서 한 번 재조회해 권한을 다시 검사한다.
- [ ] 비밀번호, 인증 코드, Google 토큰 및 원본 클레임을 users에 저장하지 않는다. 외부 API용 장기 권한은 추후 별도 설계한다.

### 3.3 Spring Boot 구성

패키지 기준은 `backend-auth-module/src/main/java/swkim/mainmodule`이다.

| 구현 단위 제안 | 책임 |
| --- | --- |
| global/config/SecurityConfig | OAuth2 Login, 요청별 인가, 세션, CSRF, 로그아웃과 API 오류 처리 |
| domain/auth/GoogleOidcUserService | 표준 OIDC 사용자 조회 위임, 검증된 이메일 확인, 계정 서비스 호출 |
| domain/user/User, UserRepository, UserService | 엔티티와 식별자 조회, 가입 및 재로그인 트랜잭션 |
| domain/auth/AccountAccessPolicy | 신규 가입 허용 범위와 기존 사용자의 활성 상태·권한 판정 |
| domain/auth/AuthController | 내 정보와 CSRF 응답. 콜백과 로그아웃은 Security 필터에 맡김 |
| domain/auth/AuthSuccessHandler, AuthFailureHandler | 고정된 프론트 경로로 복귀, 실패 코드 전달 및 임시 인증 상태 정리 |

계정 정책 검사는 인증 성공 전에 끝낸다. 사용자가 정지되거나 관리자 권한을 잃은 경우 다음 보호 요청부터 반영한다. 권한이 바뀌었는데 세션에 과거 권한만 남으면 세션을 무효화하고 재인증을 요구한다. 계정 상태를 확인할 수 없는 DB 장애에서는 접근을 허용하지 않는다.

### 3.4 API 계약과 프론트 인계

| 요청 또는 상황 | 응답 및 처리 |
| --- | --- |
| GET /api/auth/me | 활성 계정 200. 본인 프로필만 반환하고 Cache-Control은 no-store |
| GET /api/auth/csrf | 200. 토큰과 전송할 헤더 이름 제공. 캐시 금지 |
| POST /api/auth/logout | 유효한 세션 및 CSRF 검증 후 204. 기존 세션 재사용 불가 |
| 무세션으로 보호된 GET 호출 | 401 AUTH_REQUIRED. HTML 로그인 페이지로 리다이렉트하지 않음 |
| 권한 부족 또는 정지 | 403 ACCESS_DENIED. 정지 계정은 기존 인증도 해제 |
| 상태 변경 요청의 CSRF 누락·불일치 | 403 CSRF_INVALID. 동작을 자동으로 재실행하지 않음 |
| Google 동의 취소, 정책 거절, 인증 오류 | 고정된 로그인 경로로 복귀. 허용된 오류 코드만 전달하고 자동 재로그인 금지 |

내 정보 응답 예시

```json
{"displayName":"테스트 사용자","email":"user@example.com","role":"USER"}
```

보호 API 오류 예시

```json
{"code":"AUTH_REQUIRED","message":"로그인이 필요합니다.","traceId":"demo-01"}
```

- [ ] 세션 쿠키는 HttpOnly, SameSite=Lax, Path=/를 기본안으로 두고 HTTPS 운영 환경에서 Secure를 적용한다. CSRF 보호를 유지하고 로그인·로그아웃 후 토큰을 다시 받는다.
- [ ] 프론트는 인증 확인 중, 비로그인, 로그인, 접근 거부, 네트워크 오류를 구분한다. 401이면 사용자 캐시를 비운다. 일반 403은 로그인 반복 없이 권한 안내를 표시한다.
- [ ] 공개 경로를 로그인 시작·콜백·CSRF 발급 등으로 제한한다. 이후 모의 API에도 동일한 인가 규칙을 적용한다. 데이터 조회 조건에는 서버가 확인한 내부 사용자 ID를 사용한다.
- [ ] 브라우저 저장소, URL, 접근 로그, 예외 본문에 비밀값을 복사하지 않는다. 콜백의 code와 state, 쿠키와 인증 헤더는 로그에서 제외한다.

### 3.5 남은 백엔드 작업 순서

[Vue 로그인 연동](../frontend/google-login-plan.md) 후 [공통 응답 규칙](api-plan.md)에 맞게 아래 작업을 진행한다.

1. [x] 로그아웃 구현과 모의 인증 검증을 완료했다. 로그인 상태에서 CSRF 누락·불일치 시 403과 세션 유지, 정상 로그아웃 시 204와 세션 무효화, 이후 내 정보 401을 확인했다. 비로그인 상태에서 CSRF 오류가 401로 반환되는 차이는 공통 오류 단계에서 확인한다.
2. [ ] ErrorCode에 HTTP 상태, 코드, 공개 메시지를 정의하고 ErrorResponse에 code, message, traceId를 담는다. 응답과 로그에 같은 추적 ID를 사용한다.
3. [ ] BusinessException과 GlobalExceptionHandler로 도메인 및 검증 예외를 변환한다. 내 정보 조회의 빈 403도 통일하고 정지 계정 세션 해제를 유지한다.
4. [ ] AuthenticationEntryPoint와 AccessDeniedHandler에서 같은 형식을 사용한다. CSRF 오류를 검증하고 OAuth2 콜백 리다이렉트를 유지한다.
5. [ ] 보호 요청에서 계정 상태와 역할을 재검증한다. MockMvc에서 성공 DTO, 204 빈 본문, MVC 및 필터의 오류 코드와 추적 ID를 검증하고 Vue 공통 오류 처리와 통합한다.

## 4. 테스트와 완료 기준

| 검증 계층 | 시나리오 | 기대 결과 |
| --- | --- | --- |
| 단위 | 이메일 검증을 통과한 Gmail, Workspace, 외부 이메일 신규 사용자 | 사전 등록 없이 자동 가입 |
| 단위 | 이메일 누락·미검증, 정지 계정 | 등록 및 인증 거절. 권한과 마지막 로그인 시각 유지 |
| MySQL 통합 | 빈 DB 마이그레이션, 재실행, 동일 계정 동시 가입 | 스키마 검증 통과, 사용자 한 행 유지 |
| MySQL 통합 | 같은 sub의 이메일 변경, 다른 sub의 같은 이메일 | 허용 정책 내에서 기존 계정 유지, 이메일 기준 자동 병합 없음 |
| MVC·Security | 미인증, USER, ADMIN, 정지 직후, CSRF 누락 | 경로별 200·401·403, 정상 로그아웃 204 |
| OIDC 통합 | 잘못된 state, 토큰 검증 실패, 사용자 취소 | 인증된 세션이 생성되지 않고 안전하게 로그인 화면으로 복귀 |
| 실제 브라우저 | 최초 로그인 → 새로고침 → 로그아웃 → 뒤로 가기 → 재로그인 | 보호 정보 재노출 없음, 동일 사용자 재사용 |
| 계정 전환 | 계정 A 로그아웃 후 계정 B로 로그인 | A의 프로필·캐시가 남지 않으며 내 정보는 B만 반환 |

모의 OIDC 사용자 주입만으로는 실제 코드 교환과 토큰 검증을 확인할 수 없다. 로컬 테스트 공급자 또는 모의 HTTP 응답으로 콜백 검증을 분리하고, 마지막에는 Google 테스트 계정으로 실제 브라우저 흐름을 확인한다.

- [ ] DB 담당이 마이그레이션과 중복 가입 테스트를 완료한다.
- [ ] 백엔드 담당이 모의 인증·권한 테스트와 `./gradlew clean build` 결과를 공유한다.
- [ ] 프론트 담당이 로그인 화면과 라우트 보호를 구현한 뒤 `npm run build` 및 세션 만료 흐름을 확인한다.
- [ ] 메인 담당이 실제 Google 로그인과 로그아웃 결과를 확인하고 공통 계획에 반영한다. 실제 키가 준비되기 전에는 실연동을 미검증으로 표시한다.

## 5. 공식 자료

- [Google OpenID Connect](https://developers.google.com/identity/openid-connect/openid-connect)에서 sub, email_verified, 인증 응답 검증 규칙을 확인한다.
- [Spring Boot 4.1 스타터 목록](https://docs.spring.io/spring-boot/4.1/reference/using/build-systems.html)과 [Spring Security OAuth2 Login](https://docs.spring.io/spring-security/reference/servlet/oauth2/login/core.html)에서 의존성과 콜백 구성을 확인한다.
- [Spring Security CSRF](https://docs.spring.io/spring-security/reference/servlet/exploits/csrf.html)와 [세션 관리](https://docs.spring.io/spring-security/reference/servlet/authentication/session-management.html)에서 SPA 토큰 갱신과 세션 처리 규칙을 확인한다.
