#!/usr/bin/env python3
"""submission_kit - 数据提交包校验器 v0

开源工具 v0.1：把数据目录打成标准提交包，本地体检，第三方可复算。

用法:
  python3 submission_kit.py pack   --src DATA_DIR --name NAME --robot ROBOT --task TASK -o OUT_DIR [--device DEV] [--scene SCENE] [--license LIC] [--consent-file FILE]
  python3 submission_kit.py check  -p PACKAGE_DIR [-o report.json]
  python3 submission_kit.py verify -p PACKAGE_DIR [-o verify_report.json]

提交包结构（Submission Package v0）:
  PACKAGE_DIR/
    manifest.json      # path+size+sha256（与白虎工具 manifest 同构）
    metadata.yaml      # 本体/任务/场景/设备/采集时间/许可/授权声明
    data/              # 数据文件
    report.json        # check 产出（含报告哈希）
"""
import argparse
import hashlib
import json
import os
import shutil
import sys

# metadata 必填字段（提交包规范 v0）
REQUIRED_META = ["name", "robot", "task", "scene", "device", "collected_at", "license", "consent"]
# 授权声明文件名（存在性检查）
CONSENT_FILES = ("CONSENT.md", "CONSENT.txt", "consent.md", "consent.txt")


def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def scan_data(data_dir):
    """递归扫描数据目录，返回 [(relpath, size, sha256)]。"""
    out = []
    for root, _dirs, files in os.walk(data_dir):
        for fn in sorted(files):
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, data_dir).replace(os.sep, "/")
            out.append((rel, os.path.getsize(full), sha256_file(full)))
    return sorted(out)


def build_manifest(data_dir):
    files = scan_data(data_dir)
    return {
        "source": "submission_kit:pack",
        "count": len(files),
        "total_bytes": sum(s for _p, s, _h in files),
        "files": [{"path": p, "size": s, "sha256": h} for p, s, h in files],
    }


def parse_simple_yaml(text):
    """极简 YAML 子集解析：仅支持顶层 key: value（值可为空），不依赖第三方库。"""
    meta = {}
    for line in text.splitlines():
        line = line.rstrip()
        if not line or line.lstrip().startswith("#") or line.endswith(":"):
            continue
        if ":" in line and not line.startswith((" ", "\t")):
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip('"').strip("'")
    return meta


def dump_simple_yaml(meta):
    lines = []
    for k in ["name", "robot", "task", "scene", "device", "collected_at", "license", "consent"]:
        if k in meta and meta[k]:
            lines.append(f"{k}: {meta[k]}")
    return "\n".join(lines) + "\n"


# ---------------- pack ----------------

def cmd_pack(args):
    src, out = args.src, args.out
    if not os.path.isdir(src):
        sys.exit(f"error: source dir not found: {src}")
    pkg = out
    data_dir = os.path.join(pkg, "data")
    os.makedirs(data_dir, exist_ok=True)
    # 拷贝数据
    for root, _dirs, files in os.walk(src):
        rel_root = os.path.relpath(root, src)
        dst_root = os.path.join(data_dir, rel_root) if rel_root != "." else data_dir
        os.makedirs(dst_root, exist_ok=True)
        for fn in files:
            shutil.copy2(os.path.join(root, fn), os.path.join(dst_root, fn))
    # manifest
    manifest = build_manifest(data_dir)
    with open(os.path.join(pkg, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    # metadata
    meta = {
        "name": args.name, "robot": args.robot, "task": args.task,
        "scene": args.scene or "", "device": args.device or "",
        "collected_at": args.collected_at or "", "license": args.license or "",
        "consent": "declared" if args.consent_file else "missing",
    }
    with open(os.path.join(pkg, "metadata.yaml"), "w", encoding="utf-8") as f:
        f.write(dump_simple_yaml(meta))
    # 授权声明文件
    if args.consent_file:
        shutil.copy2(args.consent_file, os.path.join(pkg, "CONSENT.md"))
    print(json.dumps({"packed": pkg, "files": manifest["count"],
                      "total_bytes": manifest["total_bytes"]}, ensure_ascii=False))


# ---------------- check ----------------

def check_package(pkg):
    """体检一个提交包，返回 (report_dict, problems_count)。"""
    findings = []
    # 1. 目录结构
    for req in ("manifest.json", "metadata.yaml", "data"):
        if not os.path.exists(os.path.join(pkg, req)):
            findings.append({"severity": "fatal", "item": "structure", "detail": f"missing {req}"})
    if not os.path.isdir(os.path.join(pkg, "data")):
        return {"package": os.path.abspath(pkg), "findings": findings, "verdict": "FAIL"}, len(findings)

    # 2. manifest 完整性：逐文件哈希复算
    mpath = os.path.join(pkg, "manifest.json")
    try:
        with open(mpath, encoding="utf-8") as f:
            manifest = json.load(f)
    except Exception as e:
        findings.append({"severity": "fatal", "item": "manifest", "detail": f"unreadable: {e}"})
        manifest = None

    if manifest is not None:
        actual = scan_data(os.path.join(pkg, "data"))
        listed = {f["path"]: f for f in manifest.get("files", [])}
        for rel, size, digest in actual:
            if rel not in listed:
                findings.append({"severity": "major", "item": "manifest", "detail": f"unlisted file: {rel}"})
            else:
                e = listed[rel]
                if e.get("size") != size or e.get("sha256") != digest:
                    findings.append({"severity": "fatal", "item": "manifest",
                                     "detail": f"hash/size mismatch: {rel}"})
        for rel in listed:
            if not os.path.exists(os.path.join(pkg, "data", rel)):
                findings.append({"severity": "fatal", "item": "manifest", "detail": f"missing file: {rel}"})

    # 3. 元数据必填字段
    meta = {}
    mepath = os.path.join(pkg, "metadata.yaml")
    if os.path.exists(mepath):
        with open(mepath, encoding="utf-8") as f:
            meta = parse_simple_yaml(f.read())
    for field in REQUIRED_META:
        if not meta.get(field):
            findings.append({"severity": "major", "item": "metadata", "detail": f"missing field: {field}"})

    # 4. 授权声明存在性
    if not any(os.path.exists(os.path.join(pkg, c)) for c in CONSENT_FILES):
        findings.append({"severity": "major", "item": "consent", "detail": "no consent declaration file"})

    # 5. 内容质量分级（可选集成，不可用则优雅降级）
    grade = None
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "quality_grade_src"))
        from quality_grade import grade as qg_grade  # noqa
        grade = qg_grade(os.path.join(pkg, "data"))
    except Exception:
        grade = None  # 优雅降级：只出结构体检报告

    report = {
        "package": os.path.abspath(pkg),
        "kit_version": "submission-kit/0.1",
        "manifest_count": manifest.get("count") if manifest else None,
        "metadata": meta,
        "grade": grade,
        "grade_note": None if grade else "quality grade module not available; structural check only",
        "findings": findings,
        "verdict": "PASS" if not findings else ("FAIL" if any(x["severity"] == "fatal" for x in findings) else "PASS_WITH_FINDINGS"),
    }
    return report, len(findings)


def cmd_check(args):
    report, _n = check_package(args.package)
    # 报告哈希：对去除 report_hash 字段后的规范化 JSON 求 SHA256
    payload = json.dumps(report, ensure_ascii=False, sort_keys=True).encode()
    report["report_hash"] = hashlib.sha256(payload).hexdigest()
    out = json.dumps(report, ensure_ascii=False, indent=1)
    if args.o:
        with open(args.o, "w", encoding="utf-8") as f:
            f.write(out)
    print(out)


# ---------------- verify ----------------

def cmd_verify(args):
    """第三方复算：只凭提交包，复算报告哈希与逐文件校验值。"""
    rpath = os.path.join(args.package, "report.json")
    result = {"package": os.path.abspath(args.package), "steps": []}
    ok = True
    # 1. 复算逐文件校验值
    mpath = os.path.join(args.package, "manifest.json")
    with open(mpath, encoding="utf-8") as f:
        manifest = json.load(f)
    mism = 0
    for fe in manifest["files"]:
        full = os.path.join(args.package, "data", fe["path"])
        if not os.path.exists(full):
            result["steps"].append({"step": "file", "path": fe["path"], "ok": False, "detail": "missing"})
            ok = False
            continue
        d = sha256_file(full)
        good = (d == fe["sha256"] and os.path.getsize(full) == fe["size"])
        result["steps"].append({"step": "file", "path": fe["path"], "ok": good})
        if not good:
            mism += 1
            ok = False
    # 2. 复算报告哈希
    if os.path.exists(rpath):
        with open(rpath, encoding="utf-8") as f:
            report = json.load(f)
        claimed = report.pop("report_hash", None)
        payload = json.dumps(report, ensure_ascii=False, sort_keys=True).encode()
        recomputed = hashlib.sha256(payload).hexdigest()
        hash_ok = (claimed == recomputed)
        result["steps"].append({"step": "report_hash", "claimed": claimed,
                                "recomputed": recomputed, "ok": hash_ok})
        if not hash_ok:
            ok = False
    else:
        result["steps"].append({"step": "report_hash", "ok": False, "detail": "report.json not found"})
        ok = False
    result["verdict"] = "VERIFIED" if ok else "MISMATCH"
    out = json.dumps(result, ensure_ascii=False, indent=1)
    if args.o:
        with open(args.o, "w", encoding="utf-8") as f:
            f.write(out)
    print(out)


def main():
    ap = argparse.ArgumentParser(description="submission_kit - 数据提交包校验器 v0.1")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("pack", help="把数据目录打成标准提交包")
    p.add_argument("--src", required=True, help="数据源目录")
    p.add_argument("--name", required=True)
    p.add_argument("--robot", required=True)
    p.add_argument("--task", required=True)
    p.add_argument("--scene", default="")
    p.add_argument("--device", default="")
    p.add_argument("--collected-at", dest="collected_at", default="")
    p.add_argument("--license", dest="license", default="")
    p.add_argument("--consent-file", dest="consent_file", default="", help="授权声明文件（拷为 CONSENT.md）")
    p.add_argument("-o", "--out", required=True, help="输出提交包目录")
    p.set_defaults(func=cmd_pack)

    p = sub.add_parser("check", help="校验提交包，输出体检报告")
    p.add_argument("-p", "--package", required=True)
    p.add_argument("-o", default="", help="报告输出路径（默认打印）")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("verify", help="第三方复算：报告哈希＋逐文件校验值")
    p.add_argument("-p", "--package", required=True)
    p.add_argument("-o", default="")
    p.set_defaults(func=cmd_verify)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
