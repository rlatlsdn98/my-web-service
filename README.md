# my-web-service

Spring Boot 백엔드와 Vue 프론트엔드를 Git 서브모듈로 관리합니다. 이 저장소에는 Docker Compose 설정과 두 모듈의 커밋 ID를 기록합니다.

## 처음 실행하기

세 비공개 저장소에 대한 읽기 권한과 Git, Docker Compose, JDK 21, Node.js 22.18 이상(22.x) 또는 24.12 이상이 필요합니다.

```sh
git clone --recurse-submodules https://github.com/rlatlsdn98/my-web-service.git
cd my-web-service
```

루트의 `.env.example`을 `.env`로 복사하고 두 비밀번호를 서로 다른 임의의 값으로 채웁니다. 기존 `.env`는 덮어쓰지 마세요. Compose와 Spring이 같은 값을 읽도록 따옴표 없이 영문과 숫자로 충분히 길게 작성하세요.

```sh
docker compose up -d
docker compose logs -f mysql
```

MySQL이 3306 포트에서 연결을 받을 준비가 되면 Ctrl+C로 로그를 닫습니다. 호스트에서는 `127.0.0.1:3307`로 접속합니다. 데이터는 각 PC의 Docker 볼륨에 저장됩니다.

백엔드와 프론트엔드는 각각 저장소 루트에서 새 터미널을 열어 실행합니다.

```sh
cd backend-main-module
./gradlew bootRun
```

Windows PowerShell에서는 `.\gradlew.bat bootRun`을 사용합니다. 백엔드는 모듈 디렉터리를 기준으로 `../.env`를 읽습니다.

```sh
cd front-main
npm ci
npm run dev
```

## 서브모듈 작업

기존 복사본을 메인 저장소에 기록된 버전으로 맞출 때는 각 모듈의 로컬 변경을 먼저 저장하고 루트에서 실행합니다.

```sh
git pull --ff-only
git submodule update --init --recursive
```

복제 또는 업데이트 직후에는 서브모듈이 특정 커밋에 고정될 수 있습니다. 코드를 수정하기 전에 해당 모듈에서 작업 브랜치를 만드세요. 모듈의 변경을 먼저 원격에 푸시한 뒤 루트에서 해당 모듈 경로를 `git add`하고 커밋 및 푸시하면 다른 PC에서도 같은 버전을 받을 수 있습니다.
