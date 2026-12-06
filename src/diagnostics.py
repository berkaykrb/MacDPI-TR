#!/usr/bin/python3
"""Read-only HTTPS checks. Never equates a local tunnel with bypass success."""
import argparse
import concurrent.futures
import localization
from localization import translate, output
import json
import subprocess
import sys
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--language", choices=["en", "tr"], default="en")
args = parser.parse_args()
localization.set_language(args.language)

HOSTS = ["example.com", "discord.com", "gateway.discord.gg", "cdn.discordapp.com",
         "www.roblox.com", "auth.roblox.com", "assetdelivery.roblox.com"]

def check(host):
    p = subprocess.run(["/usr/bin/curl", "--noproxy", "*", "--connect-timeout", "8",
        "--max-time", "15", "--silent", "--show-error", "--output", "/dev/null",
        "--write-out", "%{http_code}", "https://" + host + "/"], capture_output=True, text=True)
    code = p.stdout.strip()
    if p.returncode == 0 and code.isdigit() and int(code) >= 100:
        return host, "TLS/HTTP yanıtı alındı (" + code + ")"
    return host, "BAŞARISIZ: " + (p.stderr.strip() or code)

output("Discord / Roblox erişim kontrolü\n", flush=True)
try:
    p = subprocess.run(["/usr/bin/python3", str(Path(__file__).with_name("controller.py")), "status"],
                       capture_output=True, text=True, timeout=5)
    active = json.loads(p.stdout)
except Exception:
    active = None
output("MacDPI TR: " + translate("açık" if active and active.get("state") == "connected" else "kapalı veya henüz hazır değil — doğrudan bağlantı ölçülüyor"), flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=7) as pool:
    for host, result in pool.map(check, HOSTS):
        output(host.ljust(25), result, flush=True)
output("\nHTTP 403/404 gibi yanıtlar da TLS bağlantısının kurulduğunu gösterir.\n"
      "Bu kontrol oturum açmayı, Roblox oyununa katılmayı veya Discord sesli sohbetini doğrulamaz.\n"
      "Bu özellikleri uygulamaların içinden ayrıca dene.", flush=True)
