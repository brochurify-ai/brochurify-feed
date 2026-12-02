#!/usr/bin/env python3
"""Auto-poster @brochurify op TikTok: pakt de vroegste nog-niet-geplaatste REEL uit
FEED.json en plaatst hem via de TikTok Content Posting API (Direct Post, FILE_UPLOAD).

Spiegelt publish_daily.py (Instagram): zelfde FEED.json, eigen state tiktok_geplaatst.json,
2 posts/dag, min 150 min tussen posts, idempotent. DRY_RUN=1 = alles behalve de echte post.

Credentials via omgevingsvariabelen (GitHub Secrets), NOOIT in de repo:
  TIKTOK_CLIENT_KEY, TIKTOK_CLIENT_SECRET, TIKTOK_REFRESH_TOKEN
Optioneel TIKTOK_SECRETS_PAT: fine-grained PAT (secrets:write) om de geroteerde
refresh-token terug te schrijven naar het repo-secret TIKTOK_REFRESH_TOKEN.

Zonder credentials stopt het script netjes (exit 0) — zo kan de workflow al bestaan
terwijl TikTok nog niet is aangesloten. Zie TIKTOK_SETUP.md.
"""
import json, os, sys, time, datetime, urllib.request, urllib.error

OPEN = "https://open.tiktokapis.com"
HERE = os.path.dirname(os.path.abspath(__file__))
FEED = os.path.join(HERE, "FEED.json")
STATE = os.path.join(HERE, "tiktok_geplaatst.json")
DRY = os.environ.get("DRY_RUN") == "1"
# Conceptroute: zet reels als concept in de TikTok-inbox (scope video.upload),
# jij tikt ze in de app live. Zo kan het publiek vóór de app-audit. Na de audit
# zet je TIKTOK_DRAFT uit -> Direct Post (video.publish), volautomatisch publiek.
DRAFT = os.environ.get("TIKTOK_DRAFT") == "1"
DAGDOEL = 2
MIN_GAP_MIN = 150

CK = os.environ.get("TIKTOK_CLIENT_KEY")
CS = os.environ.get("TIKTOK_CLIENT_SECRET")
RT = os.environ.get("TIKTOK_REFRESH_TOKEN")


def _req(url, data=None, headers=None, method=None):
    h = {"User-Agent": "brochurify-bot"}
    h.update(headers or {})
    if isinstance(data, dict):
        data = json.dumps(data).encode()
        h.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def refresh_access_token():
    body = (f"client_key={CK}&client_secret={CS}"
            f"&grant_type=refresh_token&refresh_token={RT}").encode()
    st, raw = _req(f"{OPEN}/v2/oauth/token/", data=body,
                   headers={"Content-Type": "application/x-www-form-urlencoded"})
    j = json.loads(raw or b"{}")
    if st != 200 or "access_token" not in j:
        sys.exit(f"token-refresh faalde ({st}): {j}")
    new_rt = j.get("refresh_token")
    if new_rt and new_rt != RT:
        _maybe_store_refresh(new_rt)
    return j["access_token"]


def _maybe_store_refresh(new_rt):
    pat = os.environ.get("TIKTOK_SECRETS_PAT")
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not (pat and repo):
        print("  LET OP: refresh-token roteerde maar geen TIKTOK_SECRETS_PAT -> "
              "volgende run kan falen; zie TIKTOK_SETUP.md"); return
    try:
        from nacl import encoding, public  # PyNaCl
    except Exception:
        print("  PyNaCl ontbreekt; kan secret niet bijwerken"); return
    api = f"https://api.github.com/repos/{repo}/actions/secrets"
    gh = {"Authorization": f"Bearer {pat}", "Accept": "application/vnd.github+json"}
    st, raw = _req(f"{api}/public-key", headers=gh)
    k = json.loads(raw)
    pk = public.PublicKey(k["key"].encode(), encoding.Base64Encoder())
    sealed = public.SealedBox(pk).encrypt(new_rt.encode())
    import base64
    payload = {"encrypted_value": base64.b64encode(sealed).decode(), "key_id": k["key_id"]}
    st, _ = _req(f"{api}/TIKTOK_REFRESH_TOKEN", data=payload, headers=gh, method="PUT")
    print("  refresh-token bijgewerkt in secrets" if st in (201, 204) else f"  secret-update faalde ({st})")


def load_json(p, default):
    try:
        with open(p) as f: return json.load(f)
    except Exception: return default


def due_now(state):
    """2/dag, min gap. Geeft True als er nu geplaatst mag worden."""
    today = datetime.date.today().isoformat()
    posts = state.get("posts", [])
    vandaag = [p for p in posts if p.get("ts", "").startswith(today)]
    if len(vandaag) >= DAGDOEL:
        return False
    if posts:
        last = max(p.get("ts", "") for p in posts)
        try:
            dt = datetime.datetime.fromisoformat(last)
            if (datetime.datetime.now() - dt).total_seconds() < MIN_GAP_MIN * 60:
                return False
        except Exception:
            pass
    return True


def next_reel(feed, done_ns):
    reels = [p for p in feed if p.get("type") == "reel" and p.get("video_url")]
    reels.sort(key=lambda p: p.get("n", 1e9))
    for p in reels:
        if p.get("n") not in done_ns:
            return p
    return None


def post_reel(token, reel):
    # video ophalen van Spaces
    vdata = urllib.request.urlopen(reel["video_url"], timeout=180).read()
    size = len(vdata)
    caption = (reel.get("caption") or "Made with brochurify.ai")[:2200]

    if DRAFT:
        # Conceptroute (video.upload): reel als CONCEPT naar de TikTok-inbox.
        # De caption kan niet via de API mee bij een concept; we printen 'm zodat
        # je 'm in de app kunt plakken als je op Posten tikt.
        print(f"  caption (plak in de app): {caption}")
        endpoint = f"{OPEN}/v2/post/publish/inbox/video/init/"
        init = {"source_info": {"source": "FILE_UPLOAD", "video_size": size,
                                "chunk_size": size, "total_chunk_count": 1}}
    else:
        # Direct Post (video.publish): plaatst meteen. Onbeschermde app = privé tot audit.
        st, raw = _req(f"{OPEN}/v2/post/publish/creator_query/", data={},
                       headers={"Authorization": f"Bearer {token}"})
        info = json.loads(raw or b"{}")
        privs = (info.get("data") or {}).get("privacy_level_options") or []
        privacy = "PUBLIC_TO_EVERYONE" if "PUBLIC_TO_EVERYONE" in privs else (
            privs[0] if privs else "SELF_ONLY")
        print(f"  privacy: {privacy} (toegestaan: {privs})")
        endpoint = f"{OPEN}/v2/post/publish/video/init/"
        init = {
            "post_info": {"title": caption, "privacy_level": privacy,
                          "disable_comment": False, "disable_duet": False, "disable_stitch": False},
            "source_info": {"source": "FILE_UPLOAD", "video_size": size,
                            "chunk_size": size, "total_chunk_count": 1},
        }

    if DRY:
        modus = "concept" if DRAFT else "direct"
        print(f"  DRY_RUN: zou reel n={reel['n']} als {modus} klaarzetten ({size} bytes, '{caption[:40]}...')")
        return "dry-run"

    st, raw = _req(endpoint, data=init, headers={"Authorization": f"Bearer {token}"})
    j = json.loads(raw or b"{}")
    if st != 200 or not (j.get("data") or {}).get("upload_url"):
        sys.exit(f"init faalde ({st}): {j}")
    upload_url = j["data"]["upload_url"]
    publish_id = j["data"]["publish_id"]

    # upload de bytes
    st, _ = _req(upload_url, data=vdata, method="PUT", headers={
        "Content-Type": "video/mp4",
        "Content-Range": f"bytes 0-{size-1}/{size}"})
    if st not in (200, 201, 206):
        sys.exit(f"upload faalde ({st})")

    # status 1x pollen (fire-and-record; TikTok verwerkt async)
    time.sleep(5)
    _req(f"{OPEN}/v2/post/publish/status/fetch/", data={"publish_id": publish_id},
         headers={"Authorization": f"Bearer {token}"})
    waar = "staat als CONCEPT in je TikTok-inbox (tik 'm live)" if DRAFT else "geplaatst"
    print(f"  {waar}: publish_id {publish_id}")
    return publish_id


def main():
    feed = load_json(FEED, [])
    if not isinstance(feed, list):
        feed = feed.get("posts", [])
    state = load_json(STATE, {"posts": []})
    done_ns = {p["n"] for p in state["posts"] if "n" in p}

    if not (CK and CS and RT):
        print("Geen TikTok-credentials (TIKTOK_CLIENT_KEY/SECRET/REFRESH_TOKEN). "
              "Niets gedaan — zie TIKTOK_SETUP.md."); return
    if not due_now(state):
        print("Nog niet aan de beurt (2/dag of min-gap). Niets gedaan."); return

    reel = next_reel(feed, done_ns)
    if not reel:
        print("Geen nog-niet-geplaatste reels meer in FEED.json."); return
    print(f"Volgende reel: n={reel['n']} {reel.get('topic')} ({reel.get('vertical')})")

    token = refresh_access_token()
    pub = post_reel(token, reel)
    if pub and not DRY:
        state["posts"].append({"n": reel["n"], "ts": datetime.datetime.now().isoformat(timespec="seconds"),
                               "publish_id": pub})
        with open(STATE, "w") as f: json.dump(state, f, indent=1)
        print("state bijgewerkt.")


if __name__ == "__main__":
    main()
