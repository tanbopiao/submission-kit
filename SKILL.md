---
name: submission-kit
description: manifest.json      # path+size+sha256（与白虎工具 manifest 同构）
---

# submission_kit - 数据提交包校验器 v0

manifest.json      # path+size+sha256（与白虎工具 manifest 同构）

## 何时使用

- 定位：manifest.json      # path+size+sha256（与白虎工具 manifest 同构）
- 详细能力边界与用法以本仓 README 为权威说明。

## 最小用法

```bash
python3 submission_kit.py pack --src ./my_data --name demo --robot QINGLOONG \
```

## 自检

```bash
# 本仓未提供独立自检命令；以 README 验证节为准
```
