#!/usr/bin/env python3
"""Eenmalige TikTok-OAuth: refresh-token ophalen voor de auto-poster.

Stap 1 (URL maken):
    python tiktok_oauth.py url --key <CLIENT_KEY>
  -> open de geprinte URL, log in als @brochurify, keur de scopes goed.
     Na goedkeuring stuurt TikTok je naar de redirect-URI met ?code=... in de adresbalk.
     Kopieer die hele code-waarde (tot aan een eventuele &).

Stap 2 (code inwisselen):
    python tiktok_oauth.py token --key <CLIENT_KEY> --secret <CLIENT_SECRET> --code <CODE>
  -> print access_token (kortlevend) + REFRESH_TOKEN. Die refresh-token zet je als secret.

Geen secrets in dit script; je geeft key/secret/code als argument mee.
Alleen stdlib.
"""
import argparse, json, sys, urllib.parse, urllib.request, urllib.error

AUTH = "https://www.tiktok.com/v2/auth/authorize/"
TOKEN = "https://open.tiktokapis.com/v2/oauth/token/"
SCOPES = "user.info.basic,video.publish,video.upload"
# Moet EXACT overeenkomen met de redirect-URI in je TikTok-app (Login Kit).
REDIRECT = "https://brochurify.ai/tiktok/callback"


def make_url(key):
    q = urllib.parse.urlencode({
        "client_key": key,
        "scope": SCOPES,
        "response_type": "code",
        "redirect_uri": REDIRECT,
        "state": "brochurify",
    })
    return f"{AUTH}?{q}"


def exchange(key, secret, code):
    # TikTok geeft de code soms URL-encoded terug (bv. %2A i.p.v. *). Decodeer eerst.
    code = urllib.parse.unquote(code)
    body = urllib.parse.urlencode({
        "client_key": key,
        "client_secret": secret,
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": REDIRECT,
    }).encode()
    req = urllib.request.Request(TOKEN, data=body, method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return {"_http_error": e.code, "body": e.read().decode(errors="replace")}


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("url"); u.add_argument("--key", required=True)
    t = sub.add_parser("token")
    t.add_argument("--key", required=True); t.add_argument("--secret", required=True)
    t.add_argument("--code", required=True)
    a = ap.parse_args()

    if a.cmd == "url":
        print("\nOpen deze URL (ingelogd als @brochurify), keur goed, kopieer daarna de code uit de adresbalk:\n")
        print(make_url(a.key)); print()
        return

    res = exchange(a.key, a.secret, a.code)
    if "_http_error" in res or "error" in res and res.get("error") not in (None, "ok"):
        print("FOUT bij token-exchange:"); print(json.dumps(res, indent=2)); sys.exit(1)
    rt = res.get("refresh_token"); at = res.get("access_token")
    print("\nGELUKT.\n")
    print("REFRESH_TOKEN (zet als secret TIKTOK_REFRESH_TOKEN):")
    print(rt)
    print(f"\n(access_token vervalt over ~{res.get('expires_in','?')}s; refresh_token ~{res.get('refresh_expires_in','?')}s. "
          "Het script ververst access zelf, dus je hoeft alleen de refresh-token te bewaren.)")
    print(f"open_id: {res.get('open_id','?')}  scope: {res.get('scope','?')}")


if __name__ == "__main__":
    main()
