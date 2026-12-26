# DevLab Gateway와 Auth 서비스

2026-12-26 · [전체 로드맵](proj-plan.md) · [공통 API 계약](../backend/api-plan.md)

업무 서비스를 독립적으로 추가할 수 있도록 Gateway를 별도 프로세스로 둔다. 소셜 로그인과 사용자 관리는 기존 Auth 서버에 모은다. 초기에는 이 두 서버와 기존 MySQL을 사용한다.

```text
브라우저 → Vue / Vite :5173 → backend-gateway-module :8080
                                ├─ backend-auth-module :8081 (Auth) → MySQL
                                └─ backend-place-module :8082 (계획) → 카카오 로컬
```

## 1. 모듈과 데이터 소유권

| 모듈 | 책임 | 데이터 |
| --- | --- | --- |
| front-main | 로그인 시작, 프로필 복원, 오류 표시 | 화면용 프로필을 메모리에 보관 |
| backend-gateway-module | Spring Cloud Gateway Server Web MVC로 메서드와 경로를 확인하고 고정된 서비스 주소로 전달 | 전용 DB나 사용자 세션 저장소 없음 |
| backend-auth-module | Google OIDC, 세션, CSRF, 가입, 정지, 역할 확인, 로그아웃 | Google 설정, 메모리 세션, MySQL users와 Flyway |
| backend-place-module (계획) | 장소 검색 입력 검증, 카카오 호출과 오류 변환 | 카카오 REST API 키, 첫 버전은 DB 없음 |

**계정 기준**은 기존 `users`의 고유 키 `(issuer, subject)`다. Auth가 검증한 제공자와 사용자 식별자로 가입·갱신한다. 이메일과 subject가 같아도 issuer가 다르면 서로 다른 `users.id`를 갖는다. 계정 연결 테이블과 이메일 기반 병합은 도입하지 않는다. 권한, 정지, 개인 데이터는 각 계정에 귀속된다. 카카오 로그인 추가 시에는 기존 필수 컬럼인 이메일을 제공받지 못한 경우의 가입 정책부터 결정한다.

## 2. 첫 단계의 라우팅 계약

Gateway는 아래 다섯 요청만 같은 경로로 Auth에 전달한다. Auth에서 로그인과 세션 검증을 직접 처리하므로 별도의 계정 조회 요청이 필요하지 않다.

| 메서드와 경로 | Auth 처리 |
| --- | --- |
| GET `/oauth2/authorization/google` | 인증 요청과 state를 세션에 저장하고 Google로 리디렉션 |
| GET `/login/oauth2/code/google` | state와 인증 결과 검증, 가입 또는 갱신, 성공·실패 리디렉션 |
| GET `/api/auth/csrf` | 공개, CSRF 헤더 이름과 토큰 반환 |
| GET `/api/auth/me` | 세션과 현재 계정 확인 후 표시 이름, 이메일, 역할 반환 |
| POST `/api/auth/logout` | CSRF와 세션 확인, 세션 무효화와 쿠키 삭제 후 204 |

- 미등록 경로, 잘못된 메서드, `/internal/**` 요청은 Auth로 전달하지 않는다. 카카오 로그인 도입 시 Gateway에 시작과 콜백 경로를 명시적으로 추가한다.
- 로그인 왕복에 필요한 쿼리, 세션 쿠키, CSRF 헤더와 응답의 `Location`, `Set-Cookie`, `Cache-Control`, `X-Trace-Id`를 보존한다. Gateway가 Google 리디렉션을 직접 따라가지 않는다.
- 외부에서 보낸 사용자 ID, 권한, 전달 호스트 헤더를 신뢰하지 않는다. 콜백의 공개 주소는 등록한 브라우저 주소와 일치해야 한다. 인증 코드, 세션 쿠키, CSRF 토큰과 프로필 본문은 기록하지 않는다.
- Auth 응답 상태와 오류 본문은 [공통 규칙](../backend/api-plan.md)에 맞춰 유지한다. Auth 장애 시 인증 성공을 가정하지 않는다. 연결 실패 시 503 AUTH_UNAVAILABLE과 요청 ID를 반환한다. Auth의 Tomcat은 상대 경로로 리디렉션해 브라우저가 내부 서버 주소로 이동하지 않게 한다. 시간 초과와 Vue 화면 표시는 후속 검증 대상이다.

## 3. 로컬 전환과 검증

1. MySQL을 준비하고 기존 `8080` 단독 실행을 종료한다. `backend-auth-module`에서 `./gradlew bootRun --args='--spring.profiles.active=google'`으로 Auth를 실행한다. 기본 수신 주소는 `127.0.0.1:8081`이다.
2. `backend-gateway-module`에서 `./gradlew bootRun`으로 Gateway를 8080에 실행한다. Vite는 기존대로 `/api`, `/oauth2`, `/login/oauth2`를 8080으로 전달한다. 브라우저는 `http://localhost:5173`을 사용한다.
3. 로그인 시작 시 Google에 전달되는 콜백이 `http://localhost:5173/login/oauth2/code/google`인지 확인한다. 성공, 동의 취소, 새로고침, 계정 전환을 브라우저에서 검증한다. 모의 테스트와 실제 Google 검증을 구분한다.
4. 비로그인 401, 정지 403 및 세션 무효화, 역할 변경 401, CSRF 오류 403 및 세션 유지, 정상 로그아웃 204를 검증한다. 잘못된 경로와 메서드는 Auth 호출 0회여야 한다.
5. 문제가 생기면 Gateway와 Auth를 종료하고 Auth를 `SERVER_PORT=8080 ./gradlew bootRun --args='--spring.profiles.active=google'`로 단독 실행한다. Auth의 메모리 세션은 재시작하면 사라지므로 재로그인이 필요하다.

운영에서는 Gateway만 외부 요청을 받는다. Auth와 업무 서버는 내부 네트워크로 제한한다. Auth를 여러 인스턴스로 늘리기 전에 세션 공유와 교차 인스턴스 로그인·로그아웃을 검증한다.

## 4. 업무 서비스 확장 계획

[장소 검색](../backend/place-plan.md)을 추가하기 전에 Gateway에서 Auth로 세션 검증을 위임하는 내부 계약과 서비스 간 인증을 구현한다. 내부 API는 브라우저에 공개하지 않는다. 서비스 간 mTLS와 허용된 호출자 검증을 적용하고 인증서 누락과 다른 서비스의 직접 호출을 거부하는지 확인한다.

1. Gateway가 보호 경로와 메서드를 확인한 후 Auth에 세션을 검증하도록 요청한다. Auth는 현재 사용자 상태와 역할을 확인하고 필요한 최소 정보만 반환한다.
2. Gateway가 권한을 검사한다. 세션이 없거나 계정이 정지됐거나 Auth 응답을 받지 못하면 업무 서비스를 호출하지 않는다. 상태 변경 요청은 CSRF 검증을 포함한다.
3. 허용된 장소 검색은 검색어와 요청 ID만 전달한다. 사용자 쿠키, 토큰과 프로필은 전달하지 않는다. 장소 서비스가 중단되어도 로그인과 내 정보 조회는 계속 동작해야 한다.

## 근거 자료

- [Spring Cloud 릴리스와 Spring Boot 호환 범위](https://spring.io/projects/spring-cloud/)
- [Gateway Server Web MVC와 Servlet 지원](https://docs.spring.io/spring-cloud-gateway/reference/spring-cloud-gateway-server-webmvc/starter.html)
- [Spring Security의 HTTP 요청 인가](https://docs.spring.io/spring-security/reference/servlet/authorization/authorize-http-requests.html)
- [OWASP 마이크로서비스 보안 지침](https://cheatsheetseries.owasp.org/cheatsheets/Microservices_Security_Cheat_Sheet.html)
