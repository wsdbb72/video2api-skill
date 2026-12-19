#!/usr/bin/env python3
"""配合站主压测: 自动提交->轮询->失败/丢失自动重试, 直到成功。"""
import sys, json, time, base64, mimetypes, urllib.request, urllib.error

sys.argv = ['video.py']
import video  # 复用 req/budget_check/价格表 (自带 <=15 积分校验)

PROMPT = "女子面部特征严格参考图片（正面照），全程保持面部、发型与图片完全一致，无换脸、无变形。该女子跳鬼步舞中的蝴蝶步：双脚快速交替滑行、原地横向穿插移动，脚下动作利落有节奏，上身放松稳定。中景全身构图，镜头轻微跟随节奏律动，室内灯光自然，动作连贯流畅。无多余人物入镜。"
IMG = "https://files.catbox.moe/fjaxie.jpeg"  # base64 通道已被对照实验证实有问题, 改走 URL

def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)

def build_body():
    return {"model": "seedance2Fast",
            "content": [{"type": "text", "text": PROMPT},
                        {"type": "image_url", "image_url": {"url": IMG}, "role": "first_frame"}],
            "resolution": "720p", "ratio": "16:9", "duration": 6}

def poll(tid):
    """轮询直到终态。返回 (终态, task_dict 或 None表示丢失)。"""
    while True:
        try:
            t = video.req("GET", f"/v1/contents/generations/tasks/{tid}")
            st = t.get("status")
            if st == "succeeded":
                return "succeeded", t
            if st in ("failed", "cancelled", "canceled"):
                return st, t
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return "lost", None
            log(f"  轮询异常 HTTP {e.code} (继续)")
        except SystemExit as e:
            if "404" in str(e) or "task_not_found" in str(e):
                return "lost", None
            log(f"  轮询异常 SystemExit: {str(e)[:120]} (继续)")
        except Exception as e:
            log(f"  轮询异常 {type(e).__name__} (继续)")
        time.sleep(12)

attempt = 0
while True:
    attempt += 1
    log(f"===== 第 {attempt} 次提交 (持续压测, 成功即停) =====")
    try:
        task = video.req("POST", "/v1/contents/generations/tasks", build_body())
    except SystemExit as e:
        log(f"提交被拒: {e}")
        break
    tid = task["id"]
    log(f"任务 {tid} (status={task.get('status')})")
    outcome, t = poll(tid)
    if outcome == "succeeded":
        log(f"成功! credits={t.get('usage',{}).get('credits')}")
        log(f"URL: {t['content']['video_url']}")
        r2 = urllib.request.Request(t["content"]["video_url"], headers={"User-Agent": "video2api-client/1.0"})
        with urllib.request.urlopen(r2, timeout=300) as resp, open("dance_video.mp4", "wb") as f:
            while True:
                c = resp.read(1 << 16)
                if not c: break
                f.write(c)
        log("SAVED: dance_video.mp4")
        break
    elif outcome == "lost":
        log(f"任务 {tid} 丢失 (404 task_not_found), ~30s 后重试")
        time.sleep(30)
    else:
        log(f"任务 {tid} 终态={outcome}: {json.dumps(t, ensure_ascii=False)[:400]}")
        time.sleep(30)
# 无限重试直到成功; Ctrl+C 或被停止时结束
