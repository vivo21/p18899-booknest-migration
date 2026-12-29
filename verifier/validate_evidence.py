#!/usr/bin/env python3
"""核对证据一致性：分支 SHA、原始运行 JSON、截图哈希、依赖清单与 README 自述。"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def git(*args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(ROOT), *args],
        text=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} 失败：{result.stderr}")
    return result.stdout.strip()


def png_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def resolve_commit(branch: str) -> str:
    for ref in (branch, f"origin/{branch}"):
        result = subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "--verify", ref],
            text=True,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
        )
        if result.returncode == 0:
            return result.stdout.strip()
    raise RuntimeError(f"找不到分支或远程引用：{branch}")


def main() -> int:
    errors: list[str] = []

    matrix_path = ROOT / "evidence" / "branch-matrix.json"
    matrix = json.loads(matrix_path.read_text(encoding="utf-8"))
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    for entry in matrix["branches"]:
        branch = entry["branch"]
        commit = entry["commit"]
        actual = resolve_commit(branch)
        if actual != commit:
            errors.append(f"{branch}: git rev-parse={actual} 与矩阵 {commit} 不一致")
        run_path = ROOT / "evidence" / "runs" / f"{branch}.json"
        if not run_path.is_file():
            errors.append(f"{branch}: 缺少原始运行 JSON")
            continue
        run = json.loads(run_path.read_text(encoding="utf-8"))
        if run.get("commit") != commit:
            errors.append(f"{branch}: 运行 JSON 的 commit 与矩阵不一致")
        verifier = run.get("checks", {}).get("verifier", {})
        summary = verifier.get("summary", {})
        if summary.get("passed") != entry["verifier_passed"]:
            errors.append(
                f"{branch}: verifier passed {summary.get('passed')} != 矩阵 {entry['verifier_passed']}"
            )
        if summary.get("failed") != entry["verifier_failed"]:
            errors.append(
                f"{branch}: verifier failed {summary.get('failed')} != 矩阵 {entry['verifier_failed']}"
            )
        if run.get("pass") != entry["pass"]:
            errors.append(f"{branch}: run.pass 与矩阵不一致")
        if run.get("pass") != entry["expected_pass"]:
            errors.append(
                f"{branch}: 实际 pass={run.get('pass')} 不符合预期 {entry['expected_pass']}"
            )
        if sorted(summary.get("failed_tests", [])) != sorted(entry.get("failed_tests", [])):
            errors.append(f"{branch}: 失败测试清单与矩阵不一致")
        if commit not in readme:
            errors.append(f"{branch}: README 未包含完整 commit {commit}")

    test_function_count = 0
    for test_file in sorted((ROOT / "verifier").glob("test_*.py")):
        for line in test_file.read_text(encoding="utf-8").splitlines():
            if line.startswith("def test_"):
                test_function_count += 1
    if matrix.get("verifier_tests") != test_function_count:
        errors.append(
            "矩阵 verifier_tests={} 与源码测试函数数 {} 不一致".format(
                matrix.get("verifier_tests"), test_function_count
            )
        )
    for entry in matrix["branches"]:
        run_path = ROOT / "evidence" / "runs" / f"{entry['branch']}.json"
        if not run_path.is_file():
            continue
        run = json.loads(run_path.read_text(encoding="utf-8"))
        summary = run.get("checks", {}).get("verifier", {}).get("summary", {})
        total = sum(
            int(summary.get(key, 0) or 0)
            for key in ("passed", "failed", "errors", "skipped")
        )
        if total != test_function_count:
            errors.append(
                f"{entry['branch']}: verifier 运行总数 {total} != 源码测试函数数 {test_function_count}"
            )

    manifest_path = ROOT / "evidence" / "screenshots" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    shots = manifest["shots"]
    if len(shots) != 10:
        errors.append(f"截图数量 {len(shots)} != 10")
    hashes: set[str] = set()
    for shot in shots:
        path = manifest_path.parent / shot["file"]
        if not path.is_file():
            errors.append(f"缺少截图 {shot['file']}")
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != shot["sha256"]:
            errors.append(f"{shot['file']}: sha256 与 manifest 不一致")
        if (shot["width"], shot["height"]) != png_size(path):
            errors.append(f"{shot['file']}: 尺寸与 manifest 不一致")
        if png_size(path) != (1440, 900):
            errors.append(f"{shot['file']}: 尺寸不是 1440x900")
        if not shot.get("tap_expect_ok"):
            errors.append(f"{shot['file']}: tap_expect_ok 不是 true")
        if digest in hashes:
            errors.append(f"{shot['file']}: sha256 与其他截图重复")
        hashes.add(digest)
    if manifest.get("unique_sha256") != len(shots):
        errors.append("manifest.unique_sha256 与截图数量不一致")

    python_packages = json.loads(
        (ROOT / "third_party" / "python_packages.json").read_text(encoding="utf-8")
    )
    node_packages = json.loads(
        (ROOT / "third_party" / "node_packages.json").read_text(encoding="utf-8")
    )
    if python_packages["total"] != len(python_packages["packages"]):
        errors.append("python_packages.total 不一致")
    if node_packages["total"] != len(node_packages["packages"]):
        errors.append("node_packages.total 不一致")
    if not (ROOT / "SOURCES.md").is_file():
        errors.append("缺少 SOURCES.md")

    environment = json.loads((ROOT / "evidence" / "environment.json").read_text(encoding="utf-8"))
    python_map = {
        pkg["name"].lower(): pkg["version"] for pkg in python_packages["packages"]
    }
    for name, version in environment.get("python_packages", {}).items():
        if python_map.get(name.lower()) != version:
            errors.append(f"environment.python_packages.{name}={version} 与依赖清单不一致")
    node_map = {
        (pkg["name"], pkg["version"]) for pkg in node_packages["packages"]
    }
    for name, version in environment.get("node_dependencies", {}).items():
        if (name, version) not in node_map:
            errors.append(f"environment.node_dependencies.{name}={version} 不在依赖清单中")

    readme_needles = [
        f"verifier {test_function_count} 条",
        "公开后端 8 条",
        "公开前端 7 条",
        f"Python {python_packages['total']} 个",
        f"Node {node_packages['total']} 个",
    ]
    for needle in readme_needles:
        if needle not in readme:
            errors.append(f"README 缺少自述数字：{needle}")
    for key in ("python", "node", "pnpm"):
        value = str(environment.get(key, ""))
        if value and value not in readme:
            errors.append(f"README 缺少环境版本 {key}={value}")
    for name, version in environment.get("python_packages", {}).items():
        if str(version) not in readme:
            errors.append(f"README 缺少 Python 版本 {name}={version}")
    for name, version in environment.get("node_dependencies", {}).items():
        if str(version) not in readme:
            errors.append(f"README 缺少 Node 版本 {name}={version}")

    if errors:
        for error in errors:
            print("ERROR:", error)
        print(f"FAILED: {len(errors)} 项不一致")
        return 1
    print(
        "OK: {} 个分支的 SHA/运行结果/失败清单/README 一致；{} 个 verifier 测试函数的源码计数、矩阵与运行总数一致；"
        "{} 张截图哈希、尺寸与断言一致；Python {} 个、Node {} 个依赖条目自洽；"
        "README 中的测试数量、依赖数量与环境版本号已与源码/清单核对。".format(
            len(matrix["branches"]),
            test_function_count,
            len(shots),
            python_packages["total"],
            node_packages["total"],
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
