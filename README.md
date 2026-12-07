# DuelLab AI — deck workshop

Django 5.2 + DRF backend and a React + TypeScript frontend. SQLite by default, PostgreSQL via env vars.
This is currently a single-user local app; the API has no authentication and should not be exposed publicly.

## Setup
### Windows (PowerShell)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
winget install --id UB-Mannheim.TesseractOCR --exact  # optional; only for screenshot import
Copy-Item .env.example .env
python manage.py migrate
python manage.py createsuperuser        # optional, for /admin
python manage.py runserver
python manage.py test
```
`pytesseract` is installed from `requirements.txt`; the optional Tesseract OCR application is installed separately.
The backend detects Tesseract on `PATH` and common Windows install paths; set `TESSERACT_CMD` in `backend/.env`
if it is installed elsewhere, then restart Django.

### Linux (Ubuntu)
```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -r requirements.txt
sudo apt install tesseract-ocr          # optional; only for screenshot import
cp .env.example .env
python manage.py migrate
python manage.py createsuperuser        # optional, for /admin
python manage.py runserver
python manage.py test
```

## Frontend
Run the backend in one terminal (`python manage.py runserver` from `backend/`), then start the UI in another:

### Windows (PowerShell)
```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

### Linux / macOS
```bash
cd frontend
npm install
npm run dev
```

Open the Vite URL shown in the terminal (normally `http://localhost:5173`). The dev server proxies `/api`
to Django at `http://127.0.0.1:8000`. Set `VITE_API_BASE_URL` in the frontend environment to use a different API URL.
The Django root (`http://127.0.0.1:8000/`) returns API information; the UI is served separately by Vite.
The UI includes deck import and match review, deck analysis and export, a searchable card library, and saved-deck editing with card search, add/remove controls, and deletion.

## Strategic intelligence
The Intelligence page creates a local report by default. In addition to deck composition, sizes, point data,
and unresolved cards, it scans recognized Main Deck effect text for explainable role signals (starter,
extender, interaction, protection, recovery, and draw). These are preliminary text-based clues, not confirmed
gameplay roles: costs, activation conditions, timing, board state, and rulings still require contextual review.
The local engine does not claim confirmed combos or invent strategic scores.

Optional recommendations use an OpenAI-compatible Chat Completions endpoint. Set `STRATEGY_AI_API_KEY` and
`STRATEGY_AI_MODEL` in `backend/.env`; `STRATEGY_AI_BASE_URL` defaults to OpenAI's API and can be changed
for another compatible provider. AI is opt-in in the UI. When requested, card names, effect text, metadata,
point data, and locally selected archetype candidates for the selected deck are sent to that provider.
The response is constrained to cards in the local candidate catalog and checked for deck evidence, valid
IDs, point status, and quantities before being shown. Recommendations remain hypotheses, not official rulings.
Provider errors are shown explicitly; they do not silently fall back to local-only analysis.

## Tactical research (Phase 6.2)

The Tactical Research workspace builds searches from the selected immutable deck version and can query:
- Reddit and specialist forums through public pages indexed by Brave Search.
- Public Facebook pages/posts only when indexed; private groups are not accessed.
- YouTube video metadata through YouTube Data API v3 (this does not download arbitrary video transcripts).
- General web results for additional community and official references.

Configure provider keys in `backend/.env` (never in the frontend):
```dotenv
TACTICAL_BRAVE_SEARCH_API_KEY=
TACTICAL_YOUTUBE_API_KEY=
TACTICAL_SEARCH_TIMEOUT_SECONDS=15
```
Brave Search is used for Reddit/forum/public-Facebook discovery. YouTube requires a Google Cloud project with YouTube Data API v3 enabled. If no provider is configured, DuelLab still returns a deck-specific query plan and clearly reports that no external results were fetched. Results retain their source URL, author/channel, publication date when available, and originating query. They are leads only: extraction of tactical sequences, local legality/sequence validation, and the persistent reusable tactics library are subsequent phases.

API: `POST /api/decks/<id>/tactical-research/?version=<n>` with optional `{"sources":["reddit","forums","youtube","facebook","web"],"max_results":6}`.

## First-run data (you must run these locally: the build sandbox could not reach YGOPRODeck)
```bash
# 1) sync card data and import API points if YGOPRODeck includes them (cached in .cache/)
python manage.py sync_cards --genesys-version 2026-08 --activate
# 2) RECOMMENDED: authoritative list from Konami. Copy the table from
#    https://www.yugioh-card.com/en/genesys/ into points.txt, then:
python manage.py import_points points.txt --list-version 2026-08-konami --unlisted-zero --activate
```
If YGOPRODeck omits Genesys point values, card synchronization still completes and reports that the
point-list import was skipped. Import the official list in step 2 to activate verified points.
`--unlisted-zero` declares the list complete (unlisted cards = 0). Without it, cards missing from a
list are reported **unverified**, never 0. New version labels are retained with their analyses;
reimporting the same label updates its point values while keeping the existing version metadata.
Konami's page and YGOPRODeck can lag behind announced updates.

## Structural rules
`FormatRules` (admin) starts with standard deck-construction defaults (Main 40–60, Extra ≤15, Side ≤10,
3 copies), flagged `verified=false` and surfaced as an info issue in every report. Set the Genesys
point budget in the same row (`default_point_budget`) or per deck (`point_budget`). Confirm all
values against the official Genesys rules, then tick `verified`.

## API (all under /api/)
| Method | Path | Purpose |
|---|---|---|
| POST | `imports/text/` `{text}` | parse text/.ydk → review payload (nothing saved) |
| POST | `imports/screenshot/` multipart `image` | OCR → review payload, every row flagged for review |
| POST | `imports/neuron/` `{url}` | best-effort public page import (disabled until `NEURON_ALLOWED_HOSTS` is set) |
| POST | `decks/` | save reviewed entries `{name, entries:[{card_id\|raw_name, section, quantity}]}` |
| GET/PUT/DELETE | `decks/<id>/` (`?version=N`) | PUT always creates a new version |
| GET | `decks/<id>/versions/`, `diff/?from=&to=` | history |
| POST | `decks/<id>/versions/<n>/restore/`, `duplicate/` | restore / copy |
| GET/POST | `decks/<id>/analysis/` | stored analysis / recompute `{point_list, budget, include_side}` |
| GET/POST | `decks/<id>/strategy/?version=N` | retrieve or generate a saved strategic report; POST accepts `{use_ai, playstyle, priority}` |
| POST | `decks/<id>/probabilities/` | exact opening-hand probabilities (see below) |
| GET | `decks/<id>/export/?format=txt\|ydk` | decklist export |
| GET | `cards/?q=`, `point-lists/` | card search, point-list versions (`POST point-lists/<id>/activate/`) |

### Probabilities
```json
{"hand_size": 5,
 "tags": {"starter": [14558127], "extender": [23434538]},
 "requirements": [{"name": "starter + extender", "min": {"starter": 1, "extender": 1}}],
 "compare_deck_sizes": [40, 60]}
```
Exact hypergeometric math (overlapping tags handled exactly). Tags are chosen by you; the app does
not judge which cards are starters. Results include the exact fraction.

## Known limitations
- YGOPRODeck and Neuron integrations are written from the docs but were not exercised live.
  Neuron share-link hosts are not hardcoded; the importer fails cleanly and asks for a screenshot/text.
- OCR works best on clear, high-resolution crops showing card names; it does not recognise card art.
  Section detection from images is not attempted (user assigns sections in review). If no names match
  the local catalog, the import now fails explicitly instead of presenting OCR noise as a deck.
- AI recommendations require an explicitly configured provider and can still be wrong; verify card effects,
  points, and rulings. The candidate pool is limited to locally cataloged cards matching detected archetypes.
- Combo finding, deck optimization, matchup analysis, and collection-aware recommendations remain future phases.
