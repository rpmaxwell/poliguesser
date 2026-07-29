# PRD: PoliGuesser — Country Outline Identification App

**Version:** 0.4  
**Status:** Draft  
**Last Updated:** 2026-04-15

---

## 1. Overview

PoliGuesser is a single-page web app that lets one or more players test their geography knowledge by identifying countries from their unlabeled political outlines. It runs in a browser, needs no accounts or logins, and is designed for casual in-person play among friends. Think of it as a pub quiz geography round you can run from your phone or laptop.

---

## 2. Goals & Non-Goals

**Goals**
- Fast, frictionless session start (no login, no install)
- Two distinct modes: solo practice and competitive turn-based challenge
- Extensible map/region system — start with four regions, add more later
- Persistent game result storage for future analysis or scoring history
- Mobile-friendly interface with an optional zoom mechanism for dense maps

**Non-Goals**
- User accounts, authentication, or leaderboards beyond the session
- Timed rounds or automatic turn advancement
- Multiplayer over a network (all players share one device)
- Monetization

---

## 3. User Stories

| As a... | I want to... | So that... |
|---|---|---|
| Solo player | Pick a region and be quizzed on random countries | I can study geography at my own pace |
| Solo player | See a running tally of my right/wrong answers | I know which countries I'm weak on |
| Party host | Add player names and pick a region | We can compete fairly on one device |
| Competitor | See whose turn it is and current scores | The game state is always clear |
| Any player | Type a guess with soft spell-checking | Near-misses aren't penalized for typos |
| Developer | Add new map regions in the future | The system stays maintainable |

---

## 4. Game Flow

### 4.1 Home Screen

Single screen with two buttons: **Practice** and **Challenge**.

No other content beyond a title/logo.

---

### 4.2 Practice Flow

```
Home → [Practice] → Map Picker → Gameplay Loop → Quit
```

**Map Picker Dialog**
- User selects from available regions: World, Europe, Asia, North America
- Each region displayed as a text name alongside a small inline SVG preview of the map — no thumbnail images
- "Start" button confirms selection

**Gameplay Loop**
- Full-screen map is displayed with all country outlines (no labels)
- One country is highlighted in red — this is the target
- Score counter in the upper corner shows `✓ N  ✗ N`; clicking/tapping it expands a panel listing each country attempted with pass/fail
- Text input at the bottom of the screen: player types their guess
- Soft spell-check (fuzzy match against territory name list) accepts near-matches within an edit-distance threshold; ambiguous matches prompt a quick confirm
- On correct guess: brief positive feedback, counter increments, new random country highlighted
- On incorrect guess: brief negative feedback, failure logged, accuracy counter updates, next country loads automatically — **no skipping, no reveal of the answer**
- "Quit" button exits and shows a session summary

---

### 4.3 Challenge Flow

```
Home → [Challenge] → Add Players → Map Picker → Gameplay Loop → Quit
```

**Add Players Screen**
- Text field to type a player name + "Add" button
- List of added players shown below; any player can be removed
- Minimum: 2 players; no enforced maximum
- "Next" advances to the Map Picker (same dialog as Practice)

**Gameplay Loop**
- Player roster displayed along the top of the screen; active player's name is highlighted (visually distinct — bold, accent color, or pill highlight)
- Same map display as Practice (highlighted country in red, no labels)
- Score shown next to each player name (starts at 0)
- Active player types their guess into the input at the bottom
  - Correct: score +1, brief positive feedback, turn advances to next player, next country loads
  - Incorrect: brief negative feedback, accuracy counter updates, turn advances to next player, next country loads — **no skipping, no reveal of the answer**
- "Quit" button exits and shows a session summary (final scores ranked)

---

## 5. Map & Country Rendering

### 5.1 Map Display Strategy

| Region | Approx. country count | Phone-readable static? |
|---|---|---|
| Europe | ~45 | Marginal — zoom likely needed |
| North America | ~23 | Yes |
| Asia | ~48 | No — zoom required |
| World | ~195 | No — zoom required |

**Decision rule:** All maps use a pannable/zoomable SVG viewport. This handles both simple and dense regions consistently and avoids needing two code paths. On initial load, the map fits the screen; the user can pinch-zoom or scroll-zoom to inspect detail.

### 5.2 SVG-Based Rendering

- Maps rendered as SVG with each country as a `<path>` element
- Each `<path>` carries a `data-territory-id` attribute tied to the `territory_dm` table
- Default fill: neutral gray or white with a visible stroke
- Highlighted country: fill `#E84040` (red), slightly thicker stroke
- No country name labels rendered at any point during gameplay
- SVG source: [Natural Earth](https://www.naturalearthdata.com/) data converted to SVG via standard GIS tooling (e.g., GDAL + Inkscape/mapshaper), stored as static assets

### 5.3 Adding Future Regions

The map system is intentionally data-driven, not geo-data-driven. Any bounded set of named territories can be a map — political countries, subnational regions, fictional geography, etc. The SVG just needs to have `<path>` elements with `data-territory-id` attributes; the backend doesn't care whether those territories are countries, NYC neighborhoods, or Middle Earth provinces.

New regions require:
1. An SVG file with correctly attributed `data-territory-id` path elements
2. Corresponding rows inserted into `territory_dm` (with `region` scoped appropriately)
3. A new entry in the region configuration list (name + SVG asset path)

No code changes required beyond the above. The only difference for non-geographic maps is that Natural Earth is no longer the source — SVGs for custom regions will need to be sourced or hand-drawn separately.

---

## 6. Guess Input & Spell Checking

There is no spell checker. The guessing rules are intentionally simple and consistent: if you can't spell it, you get it wrong — the same standard for every player, on every device.

Two silent affordances only:

1. **Diacritic normalization.** Both the input and the canonical name are stripped of accents before comparison. `Cote d'Ivoire` accepts for `Côte d'Ivoire`; `Reunion` accepts for `Réunion`. This happens invisibly — no prompt, no confirmation.
2. **Alternate name matching.** A curated `alternate_names[]` list per territory allows explicitly approved aliases. These are editorially decided, not auto-generated. The full name must still be correct — omitting `stan`, `Islands`, `Republic of`, etc. is wrong.

**Nothing else.** No Levenshtein, no "Did you mean?", no auto-correct. The rationale: any spell-check system that knows geography well enough to suggest "Kyrgyzstan" from "Kirzan" doesn't exist off the shelf, and a hand-rolled one would be inconsistent and gameable. The fairest rule is no rule: type it right or take the miss.

**Input flow:**
1. Player types guess, presses Enter
2. Normalize both input and all candidate names: strip diacritics, lowercase, trim whitespace
3. Check normalized input against normalized canonical name and all `alternate_names`
4. Match → correct; no match → incorrect
5. Input cleared, next territory loads

**UX note:** The input is always cleared and re-focused after each resolved guess. No prompts, no popups.

---

## 7. Session Summary Screen

Shown when the user quits either mode.

**Practice:** Total attempts, correct count, incorrect count, list of missed countries.  
**Challenge:** Final ranked leaderboard with each player's score; "Play Again" button returns to Home.

---

## 8. Data Model

### 8.1 `session_ft` (session fact table)

| Column | Type | Notes |
|---|---|---|
| `session_id` | UUID PK | Generated at session start |
| `ip` | VARCHAR | Client IP, for analytics |
| `device_type` | VARCHAR | `mobile` / `tablet` / `desktop` |
| `session_type` | VARCHAR | `practice` / `challenge` |
| `map_region` | VARCHAR | e.g., `europe`, `world` |
| `created_at` | TIMESTAMP | UTC |

### 8.2 `game_dm` (individual guess dimension)

| Column | Type | Notes |
|---|---|---|
| `guess_id` | UUID PK | |
| `session_id` | UUID FK → session_ft | |
| `player` | VARCHAR | Player name; `'solo'` for Practice mode |
| `quiz_territory_id` | INTEGER FK → territory_dm | Territory that was shown |
| `guessed_territory_id` | INTEGER FK → territory_dm | Territory the player resolved to (via direct match or confirmed spell-check suggestion) |
| `is_correct` | BOOLEAN | |
| `guessed_at` | TIMESTAMP | UTC |

### 8.3 `territory_dm` (territory dimension)

| Column | Type | Notes |
|---|---|---|
| `territory_id` | INTEGER PK | |
| `territory_name` | VARCHAR | Canonical name |
| `alternate_names` | TEXT | JSON array of approved aliases; checked alongside canonical name |
| `region` | VARCHAR | e.g., `europe`, `world` |
| `svg_path_id` | VARCHAR | Matches `data-territory-id` in SVG assets |
| `area_km2` | FLOAT | Optional; useful for future difficulty weighting |

---

## 9. Technical Architecture

### 9.1 Stack

| Layer | Technology |
|---|---|
| Frontend | Vanilla JavaScript + HTML/CSS (no framework required) |
| Backend | Python / FastAPI |
| Database | SQLite |
| Dependency management | `uv` + `pyproject.toml` |
| Hosting | DigitalOcean Droplet (Ubuntu) |
| Reverse proxy | Nginx |
| Process manager | `systemd` or `supervisord` |

### 9.2 API Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/regions` | List available map regions with metadata |
| `GET` | `/api/territories?region=europe` | Fetch territory list for a region |
| `POST` | `/api/sessions` | Create a new session, returns `session_id` |
| `POST` | `/api/guesses` | Record a single guess |
| `GET` | `/api/sessions/{session_id}/summary` | Retrieve session results |

### 9.3 Static Assets

- SVG map files served directly by Nginx (no Python involvement in map delivery)
- Kept in `/static/maps/` directory
- Gzip-compressed; world SVG may be 500KB–2MB depending on detail level

### 9.4 Deployment Notes

- Single Droplet (1 GB RAM is sufficient for this traffic profile)
- FastAPI served via `uvicorn` behind Nginx
- SQLite database file stored on the Droplet, outside the web root; no separate DB process required
- HTTPS via Let's Encrypt / Certbot
- `pyproject.toml` defines all Python dependencies; `uv sync` provisions the environment
- SQLite is appropriate here: sessions are low-volume, writes are non-concurrent (one device, one game at a time), and the operational simplicity over PostgreSQL is significant. If traffic ever grows to a scale where concurrent writes become a problem, migration to PostgreSQL is straightforward since the schema is simple.

---

## 10. Frontend UX Details

- **No page reloads:** All state transitions are DOM manipulation or fetch calls
- **Map zoom:** SVG pan/zoom via a lightweight library (e.g., `svg-pan-zoom`) or native pointer events
- **Highlight transition:** CSS transition on fill color (0.2s ease) when a new country is selected
- **Guess input:** Autofocused after each answer; cleared on submission
- **Correct answer feedback:** Brief green flash on highlighted country + "✓ Correct!" text
- **Wrong answer feedback:** Brief red pulse on the highlighted country + "✗ Incorrect" text; play advances immediately, answer never shown
- **Responsive layout:** Input and player bar stick to bottom/top respectively; map fills remaining viewport height

---

## 11. Resolved Decisions

| # | Question | Decision |
|---|---|---|
| 1 | Skip behavior | No skips. Player must submit a guess. No answer is ever revealed. Wrong answer advances play. |
| 2 | Country repeats | Full shuffle, then re-shuffle and cycle — infinite play. |
| 3 | Difficulty weighting | Pure random for v1. Defer until empirical data on per-country difficulty is available. |
| 4 | Alternate name tolerance | Curated per-territory editorial list. Fun/reasonable aliases allowed (e.g., "Republic of China" for Taiwan); shortcuts and colloquialisms not accepted. Accent omission always forgiven via silent normalization. No spell checker — if you can't spell it, you get it wrong. |
| 5 | SVG data source | Natural Earth (public domain) for real-world geographic maps. Custom/hand-drawn SVGs for non-geographic maps (neighborhoods, fictional worlds, etc.). The rendering system is map-agnostic. |

---

## 12. Out of Scope for v1

- Online multiplayer (each player on their own device)
- Timed mode
- Difficulty tiers
- User accounts or persistent history across sessions
- Sound effects
- Hint system
- Non-geographic map packs (NYC neighborhoods, Middle Earth, etc.) — architecture supports them; asset creation deferred
