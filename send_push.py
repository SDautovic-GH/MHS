#!/usr/bin/env python3
"""
Send a Web Push notification trigger to the MHS Sports Cloudflare Worker.
Zero external dependencies. Exits cleanly as a no-op if PUSH_WORKER_URL
or PUSH_ADMIN_TOKEN is not configured in the environment.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request


def main():
    parser = argparse.ArgumentParser(description="Trigger MHS Sports Web Push alerts.")
    parser.add_argument("--sport", default="all", help="Sport key or 'all'.")
    parser.add_argument("--title", default="MHS Sports", help="Notification title.")
    parser.add_argument("--body", default="New scores or schedule updates are live.", help="Notification body.")
    parser.add_argument("--url", default="./", help="Target URL on tap.")
    args = parser.parse_args()

    worker_url = os.environ.get("PUSH_WORKER_URL", "").strip().rstrip("/")
    admin_token = os.environ.get("PUSH_ADMIN_TOKEN", "").strip()

    if not worker_url or not admin_token:
        print("[*] Push notifications not configured (set PUSH_WORKER_URL and PUSH_ADMIN_TOKEN); skipping.")
        return 0

    endpoint = f"{worker_url}/send"
    payload = json.dumps({
        "sport": args.sport,
        "title": args.title,
        "body": args.body,
        "url": args.url,
    }).encode("utf-8")

    req = urllib.request.Request(
        endpoint,
        data=payload,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {admin_token}",
            "User-Agent": "MHS-Sports-Push-Trigger/1.0",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            result = resp.read().decode("utf-8")
            print(f"[✓] Push sent: {result}")
            return 0
    except urllib.error.HTTPError as e:
        print(f"[-] Push endpoint returned HTTP {e.code}: {e.read().decode('utf-8', errors='replace')}", file=sys.stderr)
        return 1
    except urllib.error.URLError as e:
        print(f"[-] Push request failed: {e.reason}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
