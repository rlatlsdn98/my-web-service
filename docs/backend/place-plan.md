# 카카오 장소 검색 서비스 계획

[로드맵](../main-architecture/proj-plan.md) · [Gateway 설계](../main-architecture/gateway-msa.md) · [공통 API 계약](api-plan.md)

**상태** 설계 단계. Gateway와 Auth의 세션 검증 및 내부 호출 인증을 준비한 뒤 독립 모듈 `backend-place-module`에 구현한다. Google 계정으로 로그인한 사용자는 추가 카카오 로그인 없이 이용할 수 있게 한다.

## 사용 흐름

1. 대시보드의 장소 검색 카드에서 `/labs/places`로 이동한다.
2. 예를 들어 ‘강남역 카페’를 입력하면 장소명과 주소를 목록으로 보여 준다. 위치 권한은 요청하지 않는다.
3. 선택한 장소를 카카오맵에 표시한다. 지도 로딩에 실패해도 목록은 유지한다. 새 검색을 시작하면 앞선 결과와 마커를 지우고, 늦게 도착한 이전 응답은 무시한다.

## API 계약 초안

| 구간 | 호출 |
| --- | --- |
| Vue → Gateway | `GET /api/places?query=강남역%20카페` |
| Gateway → Auth | 내부 세션 검증 요청, 계약은 업무 서비스 연결 전 확정 |
| Gateway → 장소 서비스 | 검증 후 `GET /internal/v1/places?query=강남역%20카페` |
| 장소 서비스 → 카카오 | `GET https://dapi.kakao.com/v2/local/search/keyword.json`에 query 전달 |

각 구간에서 검색어의 앞뒤 공백을 제거하고 URL 파라미터로 한 번만 인코딩한다. 첫 버전은 첫 페이지의 목록만 반환한다. 아래는 실제 장소와 무관한 모의 응답이다.

```json
{
  "items": [
    {
      "id": "mock-1",
      "name": "예시 카페",
      "address": "예시로 12",
      "latitude": 37.5,
      "longitude": 127.03
    }
  ]
}
```

카카오 응답의 x는 경도, y는 위도로 변환한다. 도로명 주소가 비어 있으면 지번 주소를 사용한다. 검색 결과가 없으면 200과 빈 items 배열을 반환한다.

## 개발 순서와 인수 기준

- [ ] `backend-place-module`과 `place-agent`를 함께 등록한다. 명시적인 로컬 모의 모드에서만 합성 데이터와 `X-Data-Source: mock` 헤더를 사용한다. 실연동 실패를 샘플로 대체하지 않는다.
- [ ] Gateway에서 GET /api/places만 추가하고 Auth에 세션 검증을 위임한다. 비로그인 401, 정지 403, 계정 확인 실패 503은 장소 서비스에 도달하지 않아야 한다.
- [ ] 공백·누락 입력은 400 INVALID_QUERY로 거부한다. 카카오 호출은 0회여야 한다. 정상 조회와 빈 결과는 각각 1회만 호출한다.
- [ ] 호출 제한 429, 외부 오류 502, 시간 초과 504를 구분한다. Vue 오류 타입과 메시지를 맞추고 요청 ID를 확인한다. 원문 응답이나 키는 오류에 포함하지 않는다.
- [ ] 서버 REST API 키와 브라우저 지도 SDK 키를 분리한다. 브라우저 키에 사용할 도메인을 등록한다. [카카오 로컬 문서](https://developers.kakao.com/docs/ko/local/dev-guide)와 [지도 소개](https://developers.kakao.com/docs/ko/kakaomap/common)에서 앱 설정과 사용 조건을 확인한다.
- [ ] [카카오맵 이용 안내](https://devtalk.kakao.com/t/faq-api/153591)에 맞춰 검색 결과는 현재 화면에서만 사용한다. 첫 버전은 DB 없이 운영하고 검색어·주소·좌표·원문 URL을 로그와 통계에서 제외한다.
- [ ] 모의 장애와 실제 키를 사용한 조회를 별도로 기록한다. 카카오 API 장애 중에도 로그인과 내 정보 조회가 동작해야 한다.
