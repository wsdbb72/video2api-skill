#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""密钥安全检查: 打包/提交前确认没有真实 key 泄漏。"""
import os, re, sys

target = sys.argv[1] if len(sys.argv) > 1 else "."
KEY_FILE = os.path.expanduser("~/.video2api_key")
real_key = ""
if os.path.exists(KEY_FILE):
    real_key = open(KEY_FILE).read().strip()

pattern = re.compile(r"sk-vgw-[A-Za-z0-9]{20,}")
hits = []
for root, dirs, files in os.walk(target):
    dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
    for f in files:
        p = os.path.join(root, f)
        try:
            text = open(p, encoding="utf-8", errors="ignore").read()
        except Exception:
            continue
        for m in pattern.finditer(text):
            if real_key and m.group(0) == real_key:
                hits.append((p, "真实 key 泄漏!"))
            else:
                hits.append((p, "疑似 key: " + m.group(0)[:12] + "..."))

if hits:
    for p, why in hits:
        print(f"[!] {p}: {why}")
    sys.exit(1)
print("OK: 未发现 key 泄漏")
