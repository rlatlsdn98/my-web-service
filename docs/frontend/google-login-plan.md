# Vue 로그인 연동 실습

2026-12-24 · [전체 로드맵](../main-architecture/proj-plan.md) · [API 계약](../backend/api-plan.md) · [백엔드 계획](../backend/google-login-plan.md)

목표는 일반 Chrome에서 직접 로그인하고, 개발하는 API를 같은 서비스 세션으로 호출하는 것이다. 프론트의 화면 보호와 별개로 서버가 모든 보호 요청의 접근 권한을 판정한다.

## 1. 화면과 세션 연결

- [x] front-main에 Vue Router와 Pinia를 설치했다. Vite는 /api, /oauth2, /login/oauth2를 백엔드에 전달한다.
- [ ] 1. src/main.ts에 Pinia와 라우터를 등록한다. App.vue는 RouterView를 렌더링하고 기존 대시보드는 views/DashboardView.vue로 옮긴다. /와 /login을 각각 새로고침하고 npm run build를 실행한다.
- [ ] 2. views/LoginView.vue에 Google 로그인 버튼과 실패 안내를 구현한다. /oauth2/authorization/google로 브라우저 전체를 이동한다. 성공 시 /, 실패 시 /login?error=...로 돌아온다. 알려진 오류만 표시하고 자동 재시도는 하지 않는다.
- [ ] 3. types/auth.ts와 api/auth.ts에 내 정보 및 CSRF 응답 타입과 호출 함수를 작성한다. stores/auth.ts에서 세션 확인 중, 로그인, 비로그인, 접근 거부, 통신 실패를 구분한다. 새로고침할 때 GET /api/auth/me로 복구한다. 401·403 응답 본문이 비어 있어도 처리한다.
- [ ] 4. 대시보드에서 실제 사용자 표시 이름, 이메일, 역할을 확인한다. 로그인 확인 전에는 이전 사용자 정보나 보호 화면을 노출하지 않는다. 프로필과 토큰은 브라우저 영구 저장소에 쓰지 않는다.
- [ ] 5. 로그인 후 GET /api/auth/csrf로 받은 headerName과 token을 POST /api/auth/logout에 사용한다. 204는 본문 파싱 없이 처리하고 사용자 상태를 비운 후 /login으로 이동한다. 로그아웃 후 토큰을 다시 받는다.
- [ ] 6. 라우트 가드로 비로그인 사용자는 /login, 접근 거부는 /access-denied로 안내한다. 네트워크 오류에는 재시도를 제공한다. 새로고침, 직접 접근, 뒤로 가기, 세션 만료와 계정 전환을 확인한다.

## 2. 공통 오류와 통합 검증

1. 백엔드의 ErrorCode, ErrorResponse, BusinessException, MVC와 Security의 공통 오류 처리, 계정 상태 및 역할 재검증을 구현한다.
2. Vue에서 code, message, traceId를 처리한다. 401이면 사용자 캐시를 지우고, 403은 접근 거부와 CSRF 오류를 구별한다. 실패한 변경 요청은 자동으로 재전송하지 않는다.
3. Gradle 테스트와 Vue 빌드를 실행한다. 실제 Chrome에서 로그인 → 새로고침 → 로그아웃 → 내 정보 401 → 다른 계정 로그인까지 확인한다. 모의 테스트와 실제 결과를 구분한다.
4. 이후 외부 API는 하나씩 백엔드 구현 → 자동 테스트 및 .http 요청 추가 → Vue 연동 → 브라우저 검증 순서로 진행한다.
