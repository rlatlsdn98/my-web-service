"""Create missing Codex roles for DevLab backend submodules, or validate only."""
import argparse
from pathlib import Path
import re
import subprocess
import tomllib

ROOT = Path(__file__).resolve().parent.parent
AGENTS = ROOT / ".codex" / "agents"


def module_roles():
    paths = subprocess.check_output(
        ["git", "config", "--file", str(ROOT / ".gitmodules"),
         "--get-regexp", r"^submodule\..*\.path$"], text=True
    )
    roles = {}
    for entry in paths.splitlines():
        path = entry.split(maxsplit=1)[1]
        if not path.startswith("backend-"):
            continue
        if not re.fullmatch(r"backend-[a-z0-9]+(-[a-z0-9]+)*", path):
            raise SystemExit(f"지원하지 않는 백엔드 경로: {path}")
        slug = path.removeprefix("backend-").removesuffix("-module")
        name = "google-auth-agent" if path == "backend-main-module" else slug + "-agent"
        if name in roles or name == "project-managing-agent":
            raise SystemExit(f"담당 이름 충돌: {name} ({path})")
        roles[name] = path
    return roles


def template(name, path):
    return f'''name = "{name}"
description = "{path}의 API, 비즈니스 로직과 테스트를 담당한다."

developer_instructions = """
최상위 docs/main-architecture/gateway-msa.md와 docs/backend/api-plan.md를 확인한다.
{path} 내부의 서비스 구현과 테스트를 담당한다. 담당 API와 데이터 소유권을 준수하고 다른 서비스의 DB에 직접 접근하지 않는다.
요청 검증, 인증 경계, 정상 응답, 의존 서비스 장애와 시간 초과를 테스트한다. 인증 정보와 개인정보는 기록하지 않는다.
담당 문서는 docs/backend/에 작성한다. 계약 영향, 검증 결과 및 남은 위험을 메인 에이전트에 전달하고 대화 기록은 직접 작성하지 않는다.
"""
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="파일을 만들지 않고 검사")
    args = parser.parse_args()
    roles = module_roles()
    existing = set()
    for file in sorted(AGENTS.glob("*.toml")):
        data = tomllib.loads(file.read_text(encoding="utf-8"))
        for key in ("name", "description", "developer_instructions"):
            if not isinstance(data.get(key), str) or not data[key].strip():
                raise SystemExit(f"{file.name}: {key} 확인 필요")
        name = data["name"]
        if name != file.stem or name in existing:
            raise SystemExit(f"{file.name}: 이름 불일치 또는 중복")
        if name in roles and roles[name] not in data["developer_instructions"]:
            raise SystemExit(f"{name}: 담당 경로 {roles[name]} 확인 필요")
        existing.add(name)
    missing = roles.keys() - existing
    if args.check and missing:
        raise SystemExit("담당 누락: " + ", ".join(sorted(missing)))
    for name in sorted(missing):
        file = AGENTS / (name + ".toml")
        with file.open("x", encoding="utf-8") as out:
            out.write(template(name, roles[name]))
        print(f"{file.name} 생성 완료. 모듈별 지침과 AGENTS.md 담당 표를 보완하세요.")
    print(f"백엔드 모듈 {len(roles)}개, 새 담당 {len(missing)}개")


if __name__ == "__main__":
    main()
