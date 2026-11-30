# TikTok auto-poster @brochurify — aanzetten

De pipeline is gebouwd en staat klaar: `tiktok_publish.py` + workflow **TikTok autopost**.
Hij hergebruikt dezelfde `FEED.json` als Instagram (109 reels met Spaces-URL + captions),
plaatst **2 reels/dag** met min 150 min ertussen, en houdt zijn eigen state bij in
`tiktok_geplaatst.json` (los van Instagram, dus de twee lopen elkaar niet in de weg).

**Hij doet nog niets** tot de onderstaande secrets gezet zijn — dat is bewust. Alleen deze
eenmalige stappen zijn nog nodig; die kan alleen jij doen (account + inloggen + goedkeuring).

## 1. TikTok-account
Maak (of gebruik) een **TikTok-account voor Brochurify**, bij voorkeur een **TikTok Business
Account** (Instellingen → Account → Overschakelen naar Business). Houd het gescheiden van je
persoonlijke profiel, net als bij Meta.

## 2. Developer-app
Op **developers.tiktok.com** → Manage apps → Connect an app:
- Voeg het product **Login Kit** toe en **Content Posting API** (Direct Post).
- Scopes: `video.publish`, `video.upload`, `user.info.basic`.
- Noteer **Client key** en **Client secret**.
- Redirect URI: een simpele (bv. `https://brochurify.ai/tiktok/callback`) voor de eenmalige OAuth.

## 3. Eenmalig autoriseren → refresh-token

Dit doe je één keer. Resultaat: één **refresh_token** (~365 dagen geldig). Het script ververst
daarmee elke run zelf de kortlevende access-token, dus dit hoeft daarna niet meer.

**Vooraf:** de **redirect-URI** in je TikTok-app (Login Kit → Redirect URI) moet EXACT
`https://brochurify.ai/tiktok/callback` zijn — zelfde waarde staat boven in `tiktok_oauth.py`.
Wijk je ervan af, pas dan `REDIRECT` in dat script aan, anders faalt stap b.

**a. Maak de inlog-URL** (vul je client key in):

```bash
python tiktok_oauth.py url --key <CLIENT_KEY>
```

**b. Open de geprinte URL**, ingelogd als **@brochurify**, en keur de scopes goed. TikTok
stuurt je daarna naar `https://brochurify.ai/tiktok/callback?code=....&state=brochurify`. Die
pagina bestaat niet (geeft een 404) — dat geeft niet. **Kopieer alleen de `code`-waarde** uit de
adresbalk (alles tussen `code=` en de `&`).

**c. Wissel de code in voor tokens** (binnen een paar minuten doen; een code vervalt snel):

```bash
python tiktok_oauth.py token --key <CLIENT_KEY> --secret <CLIENT_SECRET> --code <CODE>
```

Dat print de **REFRESH_TOKEN**. Die ene waarde heb je nodig in stap 4. (Krijg je een fout over
de code, doe stap a+b opnieuw voor een verse code.)

## 4. Drie GitHub-secrets (repo brochurify-ai/brochurify-feed)
Settings → Secrets and variables → Actions → New repository secret:
- `TIKTOK_CLIENT_KEY`
- `TIKTOK_CLIENT_SECRET`
- `TIKTOK_REFRESH_TOKEN`
Optioneel `TIKTOK_SECRETS_PAT` (fine-grained PAT met **Secrets: write** op deze repo): dan
schrijft het script een geroteerde refresh-token zelf terug, zodat het nooit stilvalt.

## 5. BELANGRIJK — audit voor publiek posten
Een **niet-geaudite** app mag van TikTok alleen naar **privé** posten (zichtbaar voor jezelf,
max 5 accounts/24u). Dat is prima om de pijplijn te testen. Voor **publiek** auto-posten moet de
app door TikTok's **audit** (App review → Content Posting API). Het script kiest automatisch
`PUBLIC_TO_EVERYONE` zodra TikTok dat toestaat, en anders privé — je hoeft in de code niets te
wijzigen na de audit.

## Testen
- Workflow **TikTok autopost** → Run workflow → `dry_run = true`: draait alles behalve de echte
  post (check dat hij de volgende reel + grootte vindt).
- Daarna `dry_run = false` voor één echte (privé) post, dan laat ik de uurcron zijn werk doen.

## TikTok Shop (apart, groter traject)
TikTok Shop is een los spoor: dat vraagt een **TikTok Shop Seller-account** (EU-onboarding met
bedrijfsverificatie, btw, bankrekening) en de **Shop Partner/Seller API** — een andere app dan
hierboven. Voor een SaaS zonder fysiek product is Shop pas zinvol als er iets tastbaars of een
affiliate-opzet is. Zeg het als je dit wilt verkennen, dan zet ik de vereisten op een rij.
