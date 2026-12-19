---
name: video2api-skill
description: |
  通过 Video2API 网关（qt.ailinyu.de）生成 AI 视频：文生视频、图生视频（首帧）、首尾帧、参考生视频。
  内置积分预算校验（单次 ≤15 积分硬性限额）、本地图片自动上传图床、提交→轮询→自动下载全流程。
  触发词：生成视频、video2api、图生视频、文生视频、qt.ailinyu.de、Seedance、Veo。
---

# Video2API 视频生成 Skill

通过 `qt.ailinyu.de`（火山引擎兼容的视频生成网关）生成 AI 视频。脚本已完成全部踩坑修复，按本流程走即可稳定出片。

## 环境准备

- API Key：`~/.video2api_key`（单行密钥，权限 600）或环境变量 `VIDEO2API_KEY`
- Python 3（仅标准库，无第三方依赖）

## 核心规则（必须遵守）

1. **单次消耗绝不超过 15 积分**：`video.py` 内置价格表和预算校验，超限组合会直接拒绝提交，不要绕过。
2. **本地图必须先传图床、以 URL 传图**：`--first-frame` 支持本地路径（脚本自动转 base64），但 **网关的 base64 通道有 bug，生成必然失败**。正确做法是先上传到可用图床拿到 URL：
   ```bash
   # freeimage.host（已验证上游可拉取, 匿名可用）
   curl -s -F "source=@/path/to/photo.jpg" \
        -F "key=6d207e02198a847aa98d0a2a901485a5" \
        -F "action=upload" -F "format=json" \
        https://freeimage.host/api/1/upload
   # 从返回 JSON 的 image.url 取链接
   ```
3. **图床可达性（已实测）**：`iili.io`(freeimage) ✅、`picsum.photos` ✅、`catbox.moe` ❌（上游拉不到，秒失败）、`sm.ms` / `0x0.st` / `telegra.ph` 不可用。
4. **内容审核**：上游（Seedance）对泳装/敏感内容有人工不可见的审核，触发时只返回「生成失败，请重新提交」。换日常着装、非敏感图片即可通过。
5. **图生视频的首帧限制**：照片就是视频第一帧，镜头只能从照片构图「拉远/固定」，无法开场即远景。要开场远景需放弃面部参考改走文生视频。

## 快速使用

```bash
# 文生视频（默认 seedance2Fast / 720p / 16:9 / 5s = 13 积分）
python3 scripts/video.py "提示词"

# 指定参数
python3 scripts/video.py "提示词" --model seedance2Fast --resolution 720p --duration 6 --ratio 9:16

# 图生视频（先传图床，再用 URL）
python3 scripts/video.py "人物动作提示词" --first-frame "https://iili.io/xxxx.jpg" --duration 6

# 首尾帧（必须成对）
python3 scripts/video.py "提示词" --first-frame URL1 --last-frame URL2

# 参考生视频
python3 scripts/video.py "提示词" --ref URL1 --ref URL2

# 只提交不等待 / 续查任务 / 查看限额内组合
python3 scripts/video.py "提示词" --no-wait
python3 scripts/video.py --query <任务id>
python3 scripts/video.py --price
```

提交后脚本自动轮询（15 秒间隔，内置网关故障重试），成功自动下载 mp4 到当前目录。

## 模型与积分价格（15 积分限额内）

| 模型 | 限额内可用 | 备注 |
|---|---|---|
| geminiOmniFlash | 3–10s 全部（4–13 分） | 最便宜 |
| seedance2Fast | 480p 4–13s（5–15）、720p 4–6s（10/13/15） | 主力推荐 |
| veo3and1Fast | 720p/1080p 4/6/8s（6/9/12）、4k 仅 4s（14） | Veo 系列唯一可用 |
| seedance2 | 480p 4–10s（6–15）、720p 仅 4s（13） | |
| veo3 / veo3and1 / seedance25 | ❌ 最低 16–30 分 | 限额内不可用 |

完整价格表内置在 `scripts/video.py` 的 `MODELS` 字典中，`--price` 可随时打印。

## 支持比例

- Seedance 系列：auto / 21:9 / 16:9 / 4:3 / 1:1 / 3:4 / 9:16
- Veo / Gemini 系列：16:9 / 9:16

## 压测 / 自动重试

`scripts/test_loop.py`：无限循环提交→轮询→失败/丢失自动重试，成功即下载退出。适合配合站长联调或网络不稳时使用：

```bash
python3 scripts/test_loop.py
```

（修改文件头部的 PROMPT / IMG 常量以适配你的任务。）

## 已知问题与坑（截至 2026-12-19 实测）

| 问题 | 现象 | 对策 |
|---|---|---|
| base64 传图 bug | 图生视频 2–2.5 分钟后 failed | 一律 URL 传图 |
| 网关重启丢任务 | 任务 running 中 404 task_not_found | test_loop.py 自动重试 |
| Cloudflare 拦 Python UA | 403 error 1010 | 脚本已带自定义 UA |
| 查询接口 502/断连 | 轮询中断 | 脚本已内置耐久重试 |
| 内容审核不透传 | 只回「生成失败」 | 换图重试；建议站长透传错误码 |

## 对站方的改进建议（实测结论）

1. 修复 base64 data URL 传图通道；
2. 上游对 catbox.moe 等图床不可达，建议文档注明可用图床或加代理；
3. 将上游错误码（如内容审核拒绝）透传给客户端。
