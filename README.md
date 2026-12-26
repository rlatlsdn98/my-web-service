# DevLab

Google 계정으로 로그인하고 하나의 대시보드에서 여러 외부 API를 실습하는 개인 프로젝트입니다.

[로컬 실행](#로컬-실행) · [인증 API](#인증-api) · [테스트](#테스트) · [개발 문서](#개발-문서)

## 주요 기능과 설계

Google이 사용자를 인증하면 DevLab이 서비스 이용 가능 여부를 판단합니다. 예를 들어 관리자가 로그인 중인 사용자의 역할을 변경하면, 서버는 다음 보호 API 요청에서 변경을 감지하고 기존 세션을 해제합니다.

| 해결할 문제 | 구현 방식 |
| --- | --- |
| 이메일이 바뀌거나 첫 로그인 요청이 동시에 들어오는 경우 | Google의 발급자와 사용자 식별자 `(issuer, subject)`를 복합 유일 키로 사용합니다. 동시 가입으로 키가 충돌하면 새 트랜잭션에서 기존 계정을 조회합니다. |
| 로그인 후 계정이 정지되거나 권한이 바뀌는 경우 | `SessionUserFilter`가 API 접근 권한 검사 전에 활성 계정과 역할을 다시 확인합니다. 검증한 사용자를 요청에 저장해 내 정보 조회에서 중복 조회를 줄입니다. |
| 새로고침하거나 세션이 만료된 경우 | Vue Router가 보호 화면 진입 전에 내 정보를 조회합니다. Pinia는 로그인, 비로그인, 접근 거부, 통신 실패를 구분합니다. |
| 로그아웃 요청이 거절된 경우 | CSRF 토큰 오류를 구분해 재시도를 안내합니다. 화면의 요청 ID로 응답 헤더와 서버 로그를 대조할 수 있습니다. |

## 시스템 구성

| 구성 요소 | 기술 | 역할 |
| --- | --- | --- |
| [프론트엔드](https://github.com/rlatlsdn98/front-main) | Vue 3, TypeScript, Vite, Vue Router, Pinia, Axios | 로그인 화면, 프로필, 라우트 보호, 오류 안내 |
| [Gateway](https://github.com/rlatlsdn98/backend-gateway-module) | Java 21, Spring Cloud Gateway Server Web MVC | 인증 경로와 메서드 확인, Auth 요청 전달 |
| [Auth](https://github.com/rlatlsdn98/backend-auth-module) | Java 21, Spring Boot 4.1, Spring Security, OAuth2 Client, Spring Data JPA | Google OpenID Connect 인증, 서버 세션, 권한 검사 |
| [데이터베이스](docker-compose.yaml) | MySQL 8.4, Flyway, Docker Compose | 사용자 정보와 계정 상태 저장, 스키마 버전 관리 |

로컬에서는 브라우저가 `http://localhost:5173`에 접속합니다. Vite가 `/api`, `/oauth2`, `/login/oauth2` 요청을 Gateway(8080)에 전달하고 Gateway가 허용된 요청만 Auth(8081)로 전달합니다. 백엔드는 Google과 인증 코드를 교환하고 MySQL에서 서비스 계정을 확인한 뒤 세션을 발급합니다.

## 로컬 실행

Git, Docker Compose, JDK 21, npm과 Node.js가 필요합니다. Node.js는 22.x 중 22.18.0 이상 또는 24.12.0 이상을 사용합니다.

### 1. 저장소 복제

Gateway, Auth와 프론트엔드는 각각 독립된 Git 저장소입니다.

```sh
git clone --recurse-submodules https://github.com/rlatlsdn98/my-web-service.git
cd my-web-service
cp -n .env.example .env
```

Windows PowerShell에서는 마지막 줄 대신 `if (!(Test-Path .env)) { Copy-Item .env.example .env }`를 사용합니다. 이미 복제한 저장소에서 모듈 폴더가 비어 있다면 `git submodule update --init --recursive`를 실행합니다.

### 2. Google 로그인과 데이터베이스 설정

[Google Cloud Console](https://console.cloud.google.com/)에서 OAuth 동의 화면을 설정하고 **웹 애플리케이션** 유형의 OAuth 클라이언트를 만듭니다. 승인된 리디렉션 URI에 아래 주소를 등록합니다.

```text
http://localhost:5173/login/oauth2/code/google
```

루트의 [`.env.example`](.env.example)을 참고해 로컬 `.env`에 다섯 값을 입력합니다.

| 환경 변수 | 입력값 |
| --- | --- |
| `MYSQL_ROOT_PASSWORD` | 로컬 MySQL 관리자 비밀번호 |
| `MYSQL_PASSWORD` | 애플리케이션 계정 `myapp`의 비밀번호 |
| `GOOGLE_CLIENT_ID` | Google 웹 클라이언트 ID |
| `GOOGLE_CLIENT_SECRET` | 해당 클라이언트의 보안 비밀 |
| `GOOGLE_REDIRECT_URI` | `http://localhost:5173/login/oauth2/code/google` |

두 비밀번호는 서로 다른 긴 임의의 영문·숫자 조합으로 정하고 따옴표 없이 입력합니다. 실제 인증 정보는 로컬 `.env`에만 저장합니다. Google에 등록한 URI와 환경 변수의 호스트, 포트, 경로를 동일하게 맞추세요.

### 3. MySQL 시작

```sh
docker compose up -d
docker compose logs -f mysql
```

MySQL이 컨테이너 내부 3306 포트에서 연결을 받을 준비가 되면 Ctrl+C로 로그 보기를 종료합니다. 백엔드는 호스트의 `127.0.0.1:3307`을 통해 `my_web_service`에 연결합니다. 처음 기동할 때 Flyway가 사용자 테이블을 생성합니다.

### 4. 백엔드와 프론트엔드 실행

저장소 루트에서 터미널 세 개를 열고 각각 실행합니다.

**Auth · 8081**

```sh
cd backend-auth-module
./gradlew bootRun --args='--spring.profiles.active=google'
```

Windows PowerShell에서는 `.\gradlew.bat bootRun --args='--spring.profiles.active=google'`을 사용합니다. 백엔드는 모듈 기준으로 `../.env`를 읽고, `google` 프로필에서 OAuth 클라이언트 설정을 불러옵니다.

Auth는 기본적으로 `127.0.0.1:8081`에서 실행됩니다. IntelliJ에서도 `google` 프로필을 사용합니다. `SERVER_ADDRESS` 또는 `SERVER_PORT`를 변경하면 Gateway의 `AUTH_BASE_URL`도 맞춰 주세요.

**Gateway · 8080**

```sh
cd backend-gateway-module
./gradlew bootRun
```

Auth 기본 연결 주소는 `http://127.0.0.1:8081`이며 `AUTH_BASE_URL`로 변경할 수 있습니다. Gateway는 DB와 Google 인증 설정을 읽지 않습니다.

**프론트엔드 · 5173**

```sh
cd front-main
npm ci
npm run dev
```

[대시보드 열기](http://localhost:5173/)에서 Google 로그인을 진행합니다. 프로필이 표시되면 새로고침 후에도 같은 계정이 유지되는지 확인합니다. 로그아웃하면 DevLab 세션이 종료되고 로그인 화면으로 돌아갑니다.

## 인증 API

| 메서드 | 경로 | 동작 |
| --- | --- | --- |
| GET | `/oauth2/authorization/google` | Google 계정 선택 화면으로 이동 |
| GET | `/login/oauth2/code/google` | 인증 콜백 처리 후 성공 시 대시보드, 실패 시 로그인 화면으로 이동 |
| GET | `/api/auth/me` | 로그인한 사용자의 표시 이름, 이메일, 역할 반환 |
| GET | `/api/auth/csrf` | 상태 변경 요청에 사용할 헤더 이름과 CSRF 토큰 반환 |
| POST | `/api/auth/logout` | 유효한 세션과 CSRF 토큰을 확인하고 로그아웃 성공 시 본문 없이 204 반환 |

인증 오류는 HTTP 상태와 함께 `code`, `message`, `traceId`를 반환합니다. `401 AUTH_REQUIRED`는 로그인이 필요한 경우입니다. `403 ACCESS_DENIED`는 계정 정지나 권한 부족, `403 CSRF_INVALID`는 CSRF 토큰이 없거나 일치하지 않는 경우입니다. `503 AUTH_UNAVAILABLE`이면 Auth가 실행 중인지, Gateway의 연결 주소와 Auth의 실제 수신 주소가 같은지 확인하세요.

## 테스트

로컬 MySQL을 실행한 상태에서 저장소 루트의 각 터미널에서 확인합니다.

```sh
# 백엔드 테스트와 빌드
cd backend-auth-module
./gradlew clean build
```

```sh
# 프론트엔드 타입 검사와 프로덕션 빌드
cd front-main
npm run build
```

백엔드 테스트는 로컬 MySQL에 임시 사용자 데이터를 생성해 가입, 재로그인, 동시 가입을 검증합니다. 실제 Google 계정 로그인과 계정 전환은 브라우저에서 확인합니다. IntelliJ HTTP Client에서는 [인증 요청 모음](api-test/Google-Auth2-Api-Test.http)으로 로그인 시작, 실패 콜백, 세션 및 CSRF 응답을 점검할 수 있습니다.

## 개발 문서

- [프로젝트 목표와 로드맵](docs/main-architecture/proj-plan.md)
- [API 계약과 오류 응답 규칙](docs/backend/api-plan.md)
- [Google 로그인 백엔드 설계](docs/backend/google-login-plan.md)
- [Vue 로그인 연동](docs/frontend/google-login-plan.md)
- [Gateway와 Auth 설계](docs/main-architecture/gateway-msa.md)
- [첫 독립 서비스 · 카카오 장소 검색 계획](docs/backend/place-plan.md)

## 서브모듈 업데이트

각 모듈의 로컬 변경 사항을 먼저 저장한 뒤 최상위 저장소에서 실행합니다.

```sh
git pull --ff-only
git submodule update --init --recursive
```

업데이트 후 서브모듈은 특정 커밋에 고정될 수 있습니다. 코드를 수정할 때는 해당 모듈에서 작업 브랜치를 만듭니다. 모듈 변경을 먼저 푸시한 뒤 최상위 저장소에서 변경된 서브모듈 경로를 커밋하면 다른 환경에서도 같은 버전을 받을 수 있습니다.
