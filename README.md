# submission_kit - 数据提交包校验器 v0

> 开源工具 v0.1：把数据目录打成标准提交包，本地体检，第三方可复算。
> 关联：OpenLoong 白虎数据集下载工具（manifest 格式同构）；内容级质量分级模块（可选集成）。

## 提交包规范（Submission Package v0）

```
PACKAGE_DIR/
  manifest.json      # path+size+sha256（与白虎工具 manifest 同构）
  metadata.yaml      # 本体/任务/场景/设备/采集时间/许可/授权声明
  data/              # 数据文件
  CONSENT.md         # 授权声明（pack --consent-file 拷入）
  report.json        # check 产出（含报告哈希）
```

metadata 必填字段：`name / robot / task / scene / device / collected_at / license / consent`。

## 用法

```bash
# 1. 打包：数据目录 → 标准提交包
python3 submission_kit.py pack --src ./my_data --name demo --robot QINGLOONG \
  --task 人机交互_可乐 --scene lab --device qinglong-v1 \
  --collected-at 2026-12-14 --license CC-BY-4.0 --consent-file ./consent.md -o ./pkg

# 2. 体检：目录结构 / manifest 逐文件哈希复算 / 元数据必填 / 授权声明
python3 submission_kit.py check -p ./pkg -o ./pkg/report.json

# 3. 第三方复算：只凭提交包，复算报告哈希＋逐文件校验值
python3 submission_kit.py verify -p ./pkg
```

## 体检判定

- `PASS`：无发现项。
- `PASS_WITH_FINDINGS`：有 major（元数据缺字段、缺授权声明、manifest 有未列文件）但无致命项。
- `FAIL`：有 fatal（manifest 哈希/大小不符、文件缺失、manifest 不可读）。

## 报告哈希

`check` 对报告（去除 `report_hash` 字段后）按 `sort_keys` 规范化 JSON 求 SHA256；`verify` 用同一算法复算比对——报告被改一个字即 MISMATCH。

## 质量分级集成（可选）

检测到质量分级模块可用时自动调用其 A/B/C/D 分级（grade 字段）；不可用时优雅降级，只出结构体检报告并在 `grade_note` 注明。当前环境未装该模块，实测走降级路径。

## 实测记录（2026-12-14，test_records/）

| 用例 | 结果 |
| --- | --- |
| pack 好数据（3 文件） | packed, 3 files, 95 bytes |
| pack 坏数据（NaN＋时间戳非单调） | packed, 1 file |
| check 好数据 | PASS，零发现项，报告哈希在位 |
| verify 好数据 | VERIFIED（3 文件＋报告哈希全过） |
| 篡改数据文件一字节 → verify | MISMATCH（episode_001.csv 拦截） |
| 篡改报告 verdict → verify | 报告哈希复算一致（见遗留项 2） |

## 遗留项

1. **数据内容级缺陷检测未做**：check 目前只做结构体检（结构/manifest/元数据/授权），NaN、时间戳非单调等内容级致命项属质量分级模块职责，待其接入后生效（本版 grade 走降级路径）。
2. **报告哈希防篡改强度有限**：verify 复算报告哈希能发现"报告与数据不一致"，但若攻击者同时重写报告与哈希则无法发现（需签名或链式哈希，候 v1）。
3. 质量分级集成路径为占位（`../quality_grade_src`），待模块部署后实测。
4. metadata.yaml 解析为极简子集（仅顶层 key: value），复杂 YAML 待需要时升级。

## Agent 一键接入

```bash
python3 submission_kit.py pack --src ./my_data --name demo --robot QINGLOONG \
```

- 自装手册：[docs/agent-setup.md](docs/agent-setup.md)
- 技能卡：[SKILL.md](SKILL.md)
