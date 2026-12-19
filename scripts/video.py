#!/usr/bin/env python3
"""
Video2API 视频生成客户端（内置积分预算校验: 单次消耗绝不超过 15 积分）
用法:
  文生视频:  python3 video.py "提示词"
  图生视频:  python3 video.py "提示词" --first-frame https://.../cat.png
  首尾帧:    python3 video.py "提示词" --first-frame URL --last-frame URL
  参考生视频: python3 video.py "提示词" --ref URL1 --ref URL2
选项:
  --model      模型 (默认 seedance2Fast; 可选 veo3/veo3and1/veo3and1Fast/seedance2Fast/seedance2/seedance25/geminiOmniFlash)
  --resolution 模型支持的分辨率档位 (默认取该模型最低价档)
  --ratio      16:9/9:16/adaptive 等 (默认 16:9)
  --duration   秒数或 auto (默认 5)
  --out        输出文件名 (默认 <任务id>.mp4)
  --no-wait    只提交任务, 打印 id 后退出
  --price      只打印各模型 15 积分以内的可用组合, 不提交任务
"""
import argparse, json, os, sys, time, urllib.request, urllib.error

BASE = "https://qt.ailinyu.de"
KEY_FILE = os.path.expanduser("~/.video2api_key")
MAX_CREDITS = 15  # 硬性限额: 单次消耗绝不能超过 15 积分

# ---- 积分价格表 (官方控制台 2026-12 数据) ----
# durations: (最小秒, 最大秒); table: 分辨率 -> [从最小秒起的积分列表]
MODELS = {
    "veo3": {
        "res": ["720p", "1080p", "4k"], "dur": (4, 8, [4, 6, 8]),
        "ratios": ["16:9", "9:16"],
        "table": {"720p": [30, 45, 60], "1080p": [30, 45, 60], "4k": [30, 45, 60]},
    },
    "veo3and1": {
        "res": ["720p", "1080p", "4k"], "dur": (4, 8, [4, 6, 8]),
        "ratios": ["16:9", "9:16"],
        "table": {"720p": [16, 25, 32], "1080p": [16, 25, 32], "4k": [24, 36, 48]},
    },
    "veo3and1Fast": {
        "res": ["720p", "1080p", "4k"], "dur": (4, 8, [4, 6, 8]),
        "ratios": ["16:9", "9:16"],
        "table": {"720p": [6, 9, 12], "1080p": [6, 9, 12], "4k": [14, 21, 28]},
    },
    "seedance2Fast": {
        "res": ["480p", "720p"], "dur": (4, 15, None),  # 4-15s 连续
        "ratios": ["auto", "21:9", "16:9", "4:3", "1:1", "3:4", "9:16"],
        "table": {"480p": [5, 6, 7, 8, 9, 10, 11, 13, 14, 15, 16, 17],
                  "720p": [10, 13, 15, 17, 20, 22, 25, 27, 30, 32, 34, 37]},
    },
    "seedance2": {
        "res": ["480p", "720p", "1080p", "4k"], "dur": (4, 15, None),
        "ratios": ["auto", "21:9", "16:9", "4:3", "1:1", "3:4", "9:16"],
        "table": {"480p": [6, 8, 9, 10, 12, 13, 15, 16, 17, 19, 20, 21],
                  "720p": [13, 16, 19, 22, 25, 28, 31, 34, 37, 40, 43, 46],
                  "1080p": [28, 35, 41, 48, 55, 62, 69, 76, 82, 89, 96, 103],
                  "4k": [110, 137, 164, 192, 219, 246, 273, 301, 328, 355, 383, 410]},
    },
    "seedance25": {
        "res": ["480p", "720p", "1080p"], "dur": (4, 30, None),
        "ratios": ["auto", "21:9", "16:9", "4:3", "1:1", "3:4", "9:16"],
        "table": {"480p": [16, 20, 24, 28, 31, 35, 39, 43, 47, 51, 55, 58, 62, 66, 70, 74, 78, 82, 85, 89, 93, 97, 101, 105, 109, 112, 116],
                  "720p": [34, 42, 50, 58, 67, 75, 83, 92, 100, 108, 116, 125, 133, 141, 149, 158, 166, 174, 183, 191, 199, 207, 216, 224, 232, 241, 249],
                  "1080p": [80, 100, 120, 140, 160, 180, 200, 219, 239, 259, 279, 299, 319, 339, 359, 379, 399, 418, 438, 458, 478, 498, 518, 538, 558, 578, 598]},
    },
    "geminiOmniFlash": {
        "res": ["默认"], "dur": (3, 10, None),
        "ratios": ["16:9", "9:16"],
        "table": {"默认": [4, 5, 7, 8, 9, 10, 12, 13]},
    },
}

def allowed_durations(m):
    d = m["dur"]
    return d[2] if d[2] else list(range(d[0], d[1] + 1))

def price_of(m, res, dur):
    if dur == "auto":
        return None
    dur_list = m["dur"][2]
    if dur_list:  # 显式时长列表 (如 veo 系列的 4/6/8)
        return m["table"][res][dur_list.index(dur)]
    return m["table"][res][dur - m["dur"][0]]  # 连续时长: 4-15s / 3-10s

def budget_check(model, res, dur):
    """返回预估积分; 超过 MAX_CREDITS 或参数非法直接退出。"""
    m = MODELS.get(model)
    if not m:
        sys.exit(f"未知模型 {model}. 可选: {', '.join(MODELS)}")
    if res not in m["res"]:
        sys.exit(f"{model} 不支持分辨率 {res}. 可选: {', '.join(m['res'])}")
    if dur != "auto":
        if dur not in allowed_durations(m):
            sys.exit(f"{model} 不支持时长 {dur}s. 可选: {allowed_durations(m)}")
    if dur == "auto":
        # auto 按实际结算, 无法预估 -> 仅当该模型所有组合都在限额内才放行
        worst = max(max(v) for v in m["table"].values())
        if worst > MAX_CREDITS:
            sys.exit(f"auto 时长按实际结算无法预估, 且 {model} 最贵组合达 {worst} 积分, 超过 {MAX_CREDITS} 上限, 拒绝提交")
        cost = worst
        print(f"[预算] auto 时长, 按 {model} 最贵组合上限 {cost} 积分 (≤{MAX_CREDITS}, 放行)")
    else:
        cost = price_of(m, res, dur)
        if cost > MAX_CREDITS:
            ok = affordable_combos(model)
            sys.exit(f"[预算] 该组合消耗 {cost} 积分, 超过 {MAX_CREDITS} 上限, 拒绝提交!\n{model} 限额内可用组合:\n  " + "\n  ".join(ok))
        print(f"[预算] {model} {res} {dur}s -> {cost} 积分 (≤{MAX_CREDITS}, 放行)")
    return cost

def args_ratio_check(m, r):
    return True

def affordable_combos(model):
    m = MODELS[model]
    out = []
    for res in m["res"]:
        for dur in allowed_durations(m):
            c = price_of(m, res, dur)
            if c <= MAX_CREDITS:
                out.append(f"{res} / {dur}s -> {c} 积分")
    return out or ["(无任何组合在限额内, 该模型不可用)"]

def get_key():
    env = os.environ.get("VIDEO2API_KEY")
    if env:
        return env.strip()
    if os.path.exists(KEY_FILE):
        return open(KEY_FILE).read().strip()
    sys.exit("未找到密钥: 请 export VIDEO2API_KEY=... 或写入 " + KEY_FILE)

def req(method, path, body=None):
    r = urllib.request.Request(BASE + path, method=method,
        headers={"Authorization": "Bearer " + get_key(),
                 "Content-Type": "application/json",
                 "User-Agent": "video2api-client/1.0",
                 "Accept": "*/*"})
    data = None
    if body is not None:
        data = json.dumps(body).encode()
    for attempt in range(40):  # 耐久重试: 网关偶发 502/限频, 约 10 分钟容忍窗口
        try:
            with urllib.request.urlopen(r, data=data, timeout=60) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
            if e.code in (429, 500, 502, 503, 504) and attempt < 39:
                time.sleep(15)
                continue
            sys.exit(f"HTTP {e.code}: {body[:500]}")
        except (urllib.error.URLError, OSError, ConnectionError) as e:  # 含 RemoteDisconnected/TimedOut
            if attempt < 39:
                time.sleep(15)
                continue
            sys.exit(f"网络错误: {e}")

def parse_duration(s):
    if s == "auto":
        return "auto"
    try:
        return int(s)
    except ValueError:
        sys.exit("--duration 需为整数秒或 auto")

def to_image_ref(u):
    """本地路径转 base64 data URL, 网络地址原样返回。"""
    import base64, mimetypes
    if os.path.exists(os.path.expanduser(u)):
        p = os.path.expanduser(u)
        mime = mimetypes.guess_type(p)[0] or "image/jpeg"
        return "data:" + mime + ";base64," + base64.b64encode(open(p, "rb").read()).decode()
    return u

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prompt", nargs="?")
    ap.add_argument("--model", default="seedance2Fast")
    ap.add_argument("--resolution", default=None)
    ap.add_argument("--ratio", default="16:9")
    ap.add_argument("--duration", default="5")
    ap.add_argument("--first-frame", dest="first_frame")
    ap.add_argument("--last-frame", dest="last_frame")
    ap.add_argument("--ref", action="append", default=[], help="参考图/视频URL, 可多次")
    ap.add_argument("--out")
    ap.add_argument("--no-wait", action="store_true")
    ap.add_argument("--price", action="store_true", help="只打印限额内可用组合")
    args = ap.parse_args()

    if args.price:
        for name in MODELS:
            print(f"== {name}")
            for line in affordable_combos(name):
                print("  " + line)
        return

    if not args.prompt:
        sys.exit('缺少提示词, 例: python3 video.py "一只猫"')

    dur = parse_duration(args.duration)
    m = MODELS.get(args.model)
    if not m:
        sys.exit(f"未知模型 {args.model}. 可选: {', '.join(MODELS)}")
    if args.ratio not in m["ratios"]:
        sys.exit(f"{args.model} 不支持比例 {args.ratio}. 可选: {', '.join(m['ratios'])}")
    res = args.resolution or m["res"][0]  # 默认取最低价档
    budget_check(args.model, res, dur)

    content = [{"type": "text", "text": args.prompt}]
    if args.first_frame:
        content.append({"type": "image_url", "image_url": {"url": to_image_ref(args.first_frame)}, "role": "first_frame"})
    if args.last_frame:
        if not args.first_frame:
            sys.exit("首尾帧必须成对提供: 缺 --first-frame")
        content.append({"type": "image_url", "image_url": {"url": to_image_ref(args.last_frame)}, "role": "last_frame"})
    for u in args.ref:
        content.append({"type": "image_url", "image_url": {"url": to_image_ref(u)}, "role": "reference_image"})

    body = {"model": args.model, "content": content,
            "resolution": res, "ratio": args.ratio,
            "duration": dur}
    task = req("POST", "/v1/contents/generations/tasks", body)
    tid = task["id"]
    print(f"任务已创建: {tid} (status={task.get('status')})")

    if args.no_wait:
        print(f"稍后查询: python3 video.py --query {tid}")
        return

    print("轮询中 (Ctrl+C 可退出, 用 --query 续查)...")
    deadline = time.time() + 1800
    while time.time() < deadline:
        time.sleep(15)
        t = req("GET", f"/v1/contents/generations/tasks/{tid}")
        st = t.get("status")
        print(f"  [{time.strftime('%H:%M:%S')}] status={st}")
        if st == "succeeded":
            url = t["content"]["video_url"]
            credits = t.get("usage", {}).get("credits")
            if credits is not None and credits > MAX_CREDITS:
                print(f"⚠️ 实际消耗 {credits} 积分, 超过 {MAX_CREDITS} 上限!")
            out = args.out or f"{tid}.mp4"
            print(f"完成! credits={credits}\n下载: {url}")
            r2 = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "video2api-client/1.0"}), timeout=300)
            with open(out, "wb") as f:
                while True:
                    chunk = r2.read(1 << 16)
                    if not chunk:
                        break
                    f.write(chunk)
            print(f"已保存: {os.path.abspath(out)}")
            return
        if st in ("failed", "cancelled", "canceled"):
            sys.exit(f"任务失败: {json.dumps(t, ensure_ascii=False)}")
    sys.exit("超时未完成, 用 --query " + tid + " 续查")

if "--query" in sys.argv:
    tid = sys.argv[sys.argv.index("--query") + 1]
    t = req("GET", f"/v1/contents/generations/tasks/{tid}")
    print(json.dumps(t, ensure_ascii=False, indent=2))
    sys.exit(0)

if __name__ == "__main__":
    main()
