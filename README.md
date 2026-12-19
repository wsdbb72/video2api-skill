# video2api-skill

[qt.ailinyu.de](https://qt.ailinyu.de)（Video2API，火山引擎兼容视频生成网关）的 WorkBuddy Skill 与命令行工具链。

## 功能

- **文生视频 / 图生视频（首帧）/ 首尾帧 / 参考生视频**
- **积分预算硬校验**：内置完整积分价格表，单次消耗超过 15 积分的组合直接拒绝提交
- **本地图自动图床上传**：规避网关 base64 通道 bug，走 URL 传图
- **自动轮询 + 耐久重试**：容忍网关 502 / 断连 / 丢任务，成功自动下载 mp4
- **压测循环**：`test_loop.py` 无限重试直到成功，适合联调

## 快速开始

```bash
# 1. 配置密钥
echo "sk-vgw-xxxx" > ~/.video2api_key && chmod 600 ~/.video2api_key
# （或 export VIDEO2API_KEY=sk-vgw-xxxx）

# 2. 文生视频
python3 scripts/video.py "一只橘猫在窗台伸懒腰，电影感镜头"

# 3. 图生视频（本地图自动上传图床走 URL）
python3 scripts/video.py "人物跳鬼步舞蝴蝶步，全身构图" \
    --first-frame /path/to/photo.jpg --ratio 9:16 --duration 6

# 4. 查看各模型 15 积分内可用组合
python3 scripts/video.py --price
```

## 可用模型（15 积分/次限额内）

| 模型 | 限额内可用组合 |
|---|---|
| geminiOmniFlash | 3–10s 全部（4–13 分） |
| seedance2Fast ⭐推荐 | 480p 4–13s、720p 4–6s |
| veo3and1Fast | 720p/1080p 4–8s、4k 仅 4s |
| seedance2 | 480p 4–10s、720p 4s |
| veo3 / veo3and1 / seedance25 | 超限不可用 |

## 安装为 WorkBuddy Skill

把本仓库放到 `~/.workbuddy/skills/video2api-skill/` 即可。

## 实测结论（2026-12-19）

| 事项 | 结论 |
|---|---|
| base64 传图 | ❌ 网关 bug，生成必失败，必须 URL 传图 |
| 图床 | iili.io ✅ / picsum ✅ / catbox ❌（上游不可达） |
| 内容审核 | 泳装等敏感图被上游静默拒绝，只报「生成失败」 |
| 任务丢失 | 网关曾出现约 2 分钟周期重启丢任务（后续版本修复中） |

## 文件

- `SKILL.md` — WorkBuddy Skill 定义（含完整流程与规则）
- `scripts/video.py` — 主客户端：提交/轮询/下载/预算校验
- `scripts/test_loop.py` — 无限重试压测脚本
