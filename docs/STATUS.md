# Backend status audit

Audit of the code against **Backend_Guide_AI_Multimodal_Travel_Decision_Agent.md** (the guide) and
**Document_2_AI_Agents_Input_Output_Contracts_and_Project_Folder_Structure.md** (Document 2).

- Date: 2026-11-15, commit `60bd57d` on `main`. Weeks 1–3 of the guide's plan (section 16) are behind us; week 4 is next.
- Method: the code itself was read (not its comments), and every route, table, key and test was listed from the running code. Tests: 543 passing (`python -m pytest`, with OTP, Postgres and Redis up). No code was changed for this audit.
- Update, later on 2026-11-15: B1, B2, B3, R1, R2, R3, R4, R6 and C5 were fixed (marked **Fixed 2026-11-15** below; 571 tests passing, ruff and mypy clean). The rest of the tables describe the audited state.

**Legend**

| Status | Meaning |
|---|---|
| **Done** | Built and working as the guide says (deviations noted) |
| **Partial** | Some of it exists; the note says what is missing |
| **Missing** | Should exist by now (weeks 1–3, or not tied to a week) and does not |
| **Later (wk N)** | Not started yet, planned for week N in section 16 |

---

## Section 3 – Folder structure

| Path | Status | Note |
|---|---|---|
| README.md, requirements.txt, .env.example, .gitignore, docker-compose.yml, Makefile | Done | pyproject.toml holds tool config only |
| contracts/models/ (7 models × input/output) | Done | 14 files, all 7 models including rank |
| contracts/agents/ parsed_request, journey, scored_journey, final_response | Done | Plus 13 support-endpoint schemas (O7); exported by `scripts/export_schemas.py` |
| app/main.py | Done | |
| app/api/routes_chat.py | Done | POST /v1/plan |
| app/api/routes_feedback.py, routes_auth.py, routes_user.py, routes_places.py, routes_voice.py, routes_admin.py, deps.py | Done | |
| app/api/routes_booking.py | Later (wk 5) | |
| app/api/routes_alerts.py | Later (wk 5) | |
| app/core/config.py, logging.py, errors.py | Done | |
| app/core/timing.py | Partial | Lives in `app/agents/orchestrator/timing.py` instead |
| app/schemas/ request, journey, scoring, response, common | Done | Plus user.py |
| app/agents/orchestrator/ graph.py, state.py | Done | Plus timing.py, nodes.py, deps.py, form.py, display.py, response.py, _compat.py |
| app/agents/conversation/ agent, parser, asr, translate, tts, geocode, prompts/ | Partial | Done (2026-11-16): agent, parser, evidence, geocode, weights, partial, prompts/ (English text). asr, translate, tts wk 5 |
| app/agents/route_planner/ agent.py, dedupe.py | Done | Plus convert.py, select.py |
| app/agents/route_planner/otp_client.py | Partial | Is `app/clients/routing_client.py` (follows the "outside calls in clients/" rule) |
| app/agents/last_mile/ agent, walking, accessibility | Done | |
| app/agents/scoring/ agent, aggregate | Done | Plus inputs.py, context.py |
| app/agents/next_bus_whatif/ agent, next_bus_rule, whatif, peak_hours | Done (2026-11-16) | Plus departures.py (later trips as journeys, gaps from the departure list) |
| app/agents/decision/ agent, filter, pareto, ranker, explain, prompts/ | Done | prompts/ empty (no LLM yet) |
| app/agents/booking/ agent, ticket | Later (wk 5) | Only `__init__.py` |
| app/agents/monitoring/ feedback_store.py | Done | |
| app/agents/monitoring/ agent.py, alerts.py | Later (wk 5–6) | |
| app/clients/ model_client, routing_client, weather_client | Done | weather_client is a stub that always returns "unknown" |
| app/clients/ traffic_client, llm_client | Partial | llm_client Done (2026-11-16) (Gemini, google-genai, LLMClient interface); traffic_client later |
| app/stubs/ crowd, delay, eta, safety, lastmile, fare, rank | Done | All 7 |
| app/data/ cache, db, gazetteer, headways | Done | Plus models.py, voice_store.py, plans.py, migrations/ |
| app/data/holidays.py | Partial | holidays_events is read in scoring/context.py; no loader |
| app/utils/ geo, i18n, sunset | Done | |
| app/utils/time.py | Missing | Time helpers are spread out (stubs/_base, schemas/common) |
| routing/, models_cache/, frontend/ | Done | Data files git-ignored |
| tests/ unit, contract, integration, e2e, fixtures | Done | See section 15 |
| scripts/ load_gtfs.py, build_headways.py | Done | Plus load_gazetteer, make_demo_gtfs, export_schemas, try_* |
| scripts/ seed_db.py, run_demo.py | Done (2026-11-15) | seed: demo user, gazetteer, demo GTFS and headways when empty; demo: logs in and posts the Rs 100 / college-by-9 request (B2 fixed) |
| scripts/ load_fares.py | Missing | |
| scripts/ export_feedback.py | Later (wk 6+) | |
| docs/ | Done | |
| deploy/ (Dockerfiles, CI) | Missing | Only `.gitkeep`; there is no Dockerfile |

## Section 4 – Configuration

| Key (guide section 4) | .env.example | config.py | Status |
|---|---|---|---|
| MODEL_BASE_URL | yes | yes | Done |
| USE_STUB_CROWD / DELAY / ETA / SAFETY / LASTMILE / FARE / RANK | yes (FARE=false, rest true) | yes | Done |
| MODEL_TIMEOUT_MS (300) | yes | yes | Done (hard limit on the whole call since 2026-11-15, B1) |
| OTP_URL, REDIS_URL, DATABASE_URL | yes | yes | Done (`postgresql+asyncpg://`) |
| LLM_API_KEY, TRAFFIC_API_KEY, WEATHER_API_KEY | yes (empty) | yes | Done (nothing reads them yet) |
| ASR_URL, TTS_URL, TRANSLATE_URL | yes | yes | Done (nothing reads them yet) |
| JWT_SECRET, DEMO_MODE, DEMO_OTP | yes | yes | Done (start-up guard since 2026-11-15, R6) |
| DEFAULT_SLACK_MIN (15), CALIBRATED_P_ON_TIME (false) | yes | yes | Done |
| CROWD_WEIGHT_THRESHOLD (0.15), MAX_EXTRA_WAIT_MIN (10), WALK_SPEED_M_PER_MIN (80) | yes | yes | Done |

All 26 guide keys are in both places with the same defaults (MODEL_BASE_URL now defaults to `http://127.0.0.1:9000`, not `localhost`). The 28 extra keys (CORS, token lifetimes, voice, geocoder, MIN_P_ON_TIME, orchestrator budgets, APP_ENV, BUDGET_ROUTE_PLANNER_RETRY_MS…) are in both files too. `.env` has no key missing from `.env.example`.

## Section 5 – Database, Redis, retention

### Tables (migration `0001_initial_schema.py`; extensions postgis and pg_trgm created)

| Table | Columns vs guide | Data loaded | Status |
|---|---|---|---|
| users | id, phone_hash, language, created_at | via login | Done |
| user_preferences | all guide columns, night_mode check (auto/on/off), + updated_at | via PUT | Done |
| plan_requests | all | via /v1/plan | Done |
| plan_results | all | via /v1/plan | Done |
| bookings | all | – | Done (table only; no writer until wk 5) |
| route_choices | all (+ id) | – | Done (table only; no writer) |
| crowd_feedback | all; **no user id**; crowd check constraint | via /v1/feedback | Done |
| trip_ratings | all (+ id); stars 1–5 | via /v1/feedback | Done |
| alerts | all | – | Done (table only) |
| model_call_log | all | via /v1/plan | Done |
| stops | all; stop_type from name keywords | demo GTFS | Done (synthetic demo feed, not the real PMPML feed) |
| routes | all | demo GTFS | Done |
| headways | all | build_headways.py | Done |
| gazetteer | all + trigram indexes | seed CSV | Done |
| auto_stands | all | **none** | Partial (no loader; lastmile input always null) |
| fare_rules | all (+ id, included_km, max_fare since migration 0002) | **none** | Partial (no loader; the fare stub uses hard-coded tariffs; C5 fixed) |
| holidays_events | all (+ id) | **none** | Partial (no loader; is_holiday is always false) |
| osm_walkways (used by last_mile/accessibility.py) | not in the guide; migration 0003 (2026-11-15) | none | Partial (table exists and is queried; no OSM loader yet, so every walk is still "unknown"; B3 fixed) |

### Redis keys

| Key | Status | Note |
|---|---|---|
| crowd:{route}:{stop}:{hour}:{daytype} (1 h) | Later (wk 6+) | No caching yet |
| safety:{entity}:{hour} (6 h) | Later (wk 6+) | |
| weather:{city}:{hour} (1 h) | Later | No weather client |
| partial:{request_id} (10 min) | Done (2026-11-16) | Draft of a clarify (texts, places, parse), merged when the answer comes |
| journeys:{request_id} (2 h) | Partial | Replaced by plan_results in Postgres (24 h) |
| geocode:{normalised_query} (24 h) | Done | Key is `geocode:{city}:{lang}:{query}`, TTL from GEOCODE_CACHE_TTL_S |
| rate:{user_id}:{minute} | Done | 60 s expiry; fails open if Redis is down |
| (extra) otp:, otp_attempts:, otp_req:, refresh: | Done | Auth keys, not in the guide |

### Retention and privacy (section 5)

| Rule | Status | Note |
|---|---|---|
| plan_results kept 24 h | Partial | expires_at is set and respected by retry; nothing deletes old rows |
| plan_requests kept 90 days | Missing | No purge job |
| Voice audio deleted after 24 h | Partial | Signed URL expires (410); `voice_store.delete_expired()` exists but **nothing runs it** (no worker) |
| crowd_feedback and route_choices without user id | Done | Neither table has a user column |
| "Delete my data" removes all user rows | Missing | No endpoint |

## Section 6 – API

| Endpoint | Status | Auth | Note |
|---|---|---|---|
| GET /health, GET /v1/models/status | Done | none | |
| GET /v1/config | Done | none | |
| POST /v1/auth/otp/request, /otp/verify, /refresh | Done | none | Demo OTP; 5 OTP requests per hour per phone |
| GET, PUT /v1/me/preferences | Done | Bearer | |
| GET /v1/places/suggest | Done | Bearer | Gazetteer trigram search; geocoder off by default |
| POST /v1/voice/upload (+ GET /v1/voice/files/{f}, signed) | Done | Bearer / signature | |
| **POST /v1/plan** | Done | Bearer + rate limit | Steps 1–5 all present; see the next table |
| POST /v1/book, GET /v1/bookings, GET /v1/bookings/{id} | Later (wk 5) | | Request/response schemas and fixtures exist |
| **POST /v1/feedback** | Done | Bearer + 20 calls/hour/user | Since 2026-11-15 (R4 fixed); rows still carry no user id |
| GET /v1/alerts | Later (wk 5) | | Schema and fixture exist |
| POST /internal/live-events | Later (wk 6+) | | |

| POST /v1/plan step | Status | Note |
|---|---|---|
| 1. Pydantic validation, user from token, `now` within 5 min | Done | 400 `clock_skew`; body user_id ignored (tested) |
| 2. Safe retry with the same request_id | Done | Only `status: ok` is replayed; error/clarify run again (so the app's Retry works); 409 if the request_id belongs to another user |
| 3. Run the orchestrator | Done | |
| 4. Store plan_requests, plan_results, model_call_log | Done | One transaction; a DB failure is logged, the response is still returned |
| 5. Return FinalResponse with latency_ms | Done | |
| Input types: form (O1) with slider weights | Done | e2e and route tests |
| Input types: text and voice | Partial | Text parsed by the Conversation agent; voice asks to type until wk 5 |
| Display enrichment (O3) | Partial | stop_name/lat/lon/route_short_name from tables. The polyline is straight lines between stops; the guide says "from OTP" (leg geometry is not requested) |

| Cross-cutting | Status | Note |
|---|---|---|
| Error format `{error: {code, message}, request_id}` | Done | Handlers for AppError, validation (422), HTTP, unexpected errors |
| Bearer auth (JWT access 15 min, refresh 30 d, refresh whitelist) | Done | |
| Rate limit: 30 plan calls/min/user | Done | /v1/plan as specified; plus 20 feedback calls/hour/user (key `feedback:{user}:{hour}`) |

## Section 7 – Shared objects and validators

| Item | Status | Note |
|---|---|---|
| ParsedRequest, Journey, ScoredJourney, FinalResponse as Pydantic models | Done | `extra="forbid"` everywhere |
| JSON schemas exported to contracts/agents (`make schemas`) | Done | A test fails if an export is stale |
| Weights: exactly six keys, sum to 1, normalise within 1e-6, else reject | Done | `schemas/common.py Weights` |
| All times +05:30 | Done | Naive times rejected; other offsets are **converted** to +05:30 rather than rejected |
| City from ID prefix (PUN:/MUM:/NSK:) | Done | Journey derives and cross-checks city; mixed cities rejected |
| Optional additions only (O3 display, O4 safety_factors, miles/variants, clarification_question) | Done | Plus next_departures, accessibility.is_known, error, latest_safe_departure |

## Section 8 – Orchestrator

| Item | Status | Note |
|---|---|---|
| State keys request … deadline | Done | Plus transit_scores and error |
| 1. Start: form built in code; text/voice to Conversation | Done | Text: Conversation agent; voice: a question until wk 5 |
| 2. Clarify: return status clarify | Done | |
| 2. Clarify: save partial parse in Redis, merge the answer | Done (2026-11-16) | |
| 3. Route planner | Done | |
| 4. Parallel fork: Last-mile ‖ transit scoring (crowd + delay) | Done | Answers reused by finish_scoring (tested: one crowd call per request) |
| 5. Finish scoring (fare, eta, safety, aggregate) | Done | |
| 6. Next-bus and What-If | Done (2026-11-16) | Agent 6 node; fills next_bus_advice, what_if, latest_safe_departure |
| 7. Decision and explanation | Done | Template text (no LLM yet) |
| 8. Display fields, response, persist | Done | Persisting is synchronous in the route, not asynchronous |
| Node wrapper: own timeout, catch, fallback, warning, timings | Done | `orchestrator/timing.py guarded()` |
| Timeouts from the section 12 budget | Done | Configurable in .env; display budget 200 ms (not in the guide) |
| Global 1.8 s deadline skips optional work | Done | Skips next_bus_what_if and display; "LLM wording becomes template" n/a until wk 5 |
| Status error only when there is no candidate | Done | routing_unavailable / no_route / outside_service_area |
| timing.py budgets, logging with request_id (section 9, Agent 1) | Done | request_id bound for the whole run |

## Section 9 – Agents, step by step

**Agent 1 Orchestrator:** Done (see section 8).

**Agent 2 Conversation and constraint: Partial (English text done 2026-11-16; voice, Hindi/Marathi wk 5)**

| Step | Status | Note |
|---|---|---|
| 1. ASR for voice | Later (wk 5) | Voice upload and storage done |
| 2. Translate keeping place names | Later (wk 5) | |
| 3. LLM with JSON schema, Pydantic validation | Done (2026-11-16) | Gemini 3.5 Flash-Lite, response_json_schema; median ~1.4 s from Pune (see LLM_TIMEOUT_MS) |
| 4. Resolve places (gazetteer trigram, geocoder, landmarks) | Done (2026-11-16) | Exact / fuzzy / ambiguous -> question; landmark words dropped; personal places asked |
| 5. Soft wishes → weights; saved defaults; night profile | Done (2026-11-16) | weights.py: high x3, low x0.2, renormalised; sliders win |
| 6. Hard limits never invented; min_p_on_time only with arrive_by | Done (2026-11-16) | evidence.py checks every number/time with its unit in the user's words |
| 7. Missing origin/destination → one question | Done (2026-11-16) | |
| 8. Confidence | Done (2026-11-16) | LLM confidence x weakest place match x 0.9 if a limit was dropped |

**Agent 3 Route planner: Done**

| Step | Status | Note |
|---|---|---|
| 1. OTP on GTFS + OSM | Done | Synthetic demo GTFS for Pune; real feed not loaded |
| 2. Mode sets walk, bus, metro, train, mixed, CAR → cab and auto | Done | |
| 3. depart_after and arrive_by | Done | Extra backwards search from arrive_by |
| 4. Next 3 departures for the best transit options | Done | `next_departures`, with a page top-up |
| 5. Dedupe identical ordered legs | Done | |
| 6. Journey with prefixed IDs | Done | |
| 7. Cap at 30; no LLM | Done | |
| Document 2 output `{candidates, engine, engine_version}` | Partial | `run()` returns only the list (see C3) |

**Agent 4 Last-mile: Partial**

| Step | Status | Note |
|---|---|---|
| 1. First/last walk from OSM walking routes | Done | OTP WALK, with a straight-line × detour fallback |
| 2. Accessibility from PostGIS | Partial | Code and table (migration 0003) done; no OSM data loaded yet, so always "unknown" (step_free false) |
| 3. Auto variant over max_walk_m, kept separately | Done | |
| 4. One lastmile batch, one fare batch | Done | Inputs nearest_auto_stand_m, weather and is_holiday are always null/false |
| 5. first_mile, last_mile, variants as in Document 2 | Done | |

**Agent 5 Scoring: Done** – one batch per model; stub on failure or timeout; never drops a journey; 10.2 inputs (weather always null, holidays empty); split into transit and finish phases for the parallel fork.

**Agent 6 Next-bus and What-If: Done (2026-11-16)** – all 7 steps. Top journeys are ordered with the Decision agent's own filter/Pareto/score (Agent 6 runs before Agent 7). The plan's next 3–4 trips, the what-if times (+20, peak, after peak) and the latest-safe steps are scored together, one batch per model. Rule in next_bus_rule.py with a reason code per failed condition; without live positions reason_code is estimate_from_schedule and live_bus_missing is added (live_arrivals hook ready for GTFS-Realtime). Peak windows per city in peak_hours.py (Mumbai and Nashik are assumptions to confirm with the ML person). Approximation: what-if and latest-safe move the journey in time without asking OTP again.

**Agent 7 Decision and explanation: Partial**

| Step | Status | Note |
|---|---|---|
| 1. Filter (over_budget, too_late on p50 arrival, over_walk_limit, low_on_time_prob) | Done | See risk R1 (unknown fare) |
| 2. Pareto on six criteria; logged, not in removed | Done | |
| 3. Min-max normalise (all equal → 0) | Done | |
| 4. Score formula | Done | Exactly the guide's formula |
| 5. Rank, then /predict/rank (stub keeps order) | Done | |
| 6. Reason codes | Done | step_free never appears while accessibility is unknown |
| 7. Facts in code → LLM → number check → template fallback | Partial | Facts and en/hi/mr templates done; LLM writer and number check later (wk 5) |
| 8. Nothing passes: closest options + named limit | Done | Ranked closest-first, so scores are not in descending order |

**Agent 8 Booking: Later (wk 5)** – only the schemas, fixtures and bookings table exist.

**Agent 9 Monitoring and feedback: Partial**

| Step | Status | Note |
|---|---|---|
| 1. Feedback rows without user id, city from route_id prefix | Done | |
| 2. Live events → alerts for active bookings | Later (wk 6+) | |
| 3. FCM push, GET /v1/alerts | Later (wk 5–6) | |
| 4. Nightly export for the ML person | Later (wk 6+) | |

## Section 10 – ML integration

### 10.1 Model client

| Item | Status | Note |
|---|---|---|
| One class, USE_STUB_<MODEL> flag per model | Done | |
| POST /predict/{model} {items}, validate against contracts/models output schema | Done | Also checks that the item count matches (M1) |
| Any failure → stub, logged | Done | |
| Timeout 300 ms per batch | Partial | httpx applies it per connection phase: measured **621 ms** against a missing server (bug B1) |
| model_call_log rows with model_version | Done | Written by /v1/plan from the per-request client; empty batches skipped |
| Warning codes crowd/delay/safety/fare_is_estimate; eta → traffic_unavailable; lastmile → is_estimate | Done | |
| model_version into ScoredJourney.model_versions | Done | |

### 10.2 Model inputs

| Model | Status | Note |
|---|---|---|
| crowd (Agent 5) | Done | Headway gaps, bus_type, holidays from DB; live_delay 0; weather null |
| crowd (Agent 6, next trips) | Done (2026-11-16) | One batch with the what-if items |
| delay | Done | |
| eta | Partial | api_eta_min always null (no traffic client), so traffic_unavailable is always set |
| safety | Done | Stops plus 2-point polylines for walk/road legs (no real geometry) |
| lastmile | Partial | nearest_auto_stand_m, weather, is_holiday always null/false |
| fare | Done | |
| rank | Done | Called once by Decision with user_id |
| feature_list.json per model (M2) | Later (wk 6+) | Not in the repo |

### 10.3 Aggregation rules (`app/agents/scoring/aggregate.py`)

| Rule | Status | Note |
|---|---|---|
| time_min_p50: walk at 80 m/min + waits + transit + delay_p50 + road eta_p50 | Done | Also adds timetable gaps between legs (transfer waits) |
| time_min_p90: same with p90 | Partial | Auto/cab mile waits use wait_p50 (MileLeg has no wait_p90) |
| slack_min: arrive_by − scheduled arrival, else DEFAULT_SLACK_MIN | Done | |
| p_on_time: minimum over transit legs; road-only curve through (p50, 0.5), (p90, 0.9), clipped 0.02–0.98 | Done | |
| total_cost_inr: every paid leg incl. last mile; estimate if any is | Done | An unknown fare counts as 0 and is flagged (risk R1) |
| crowd: worst transit leg; cab-only Low, 0, seat 1 | Done | No answer at all → Medium 0.5 (extension) |
| safety_score: lowest of stops and segments | Done | Factors kept as safety_factors (O4) |
| walk_m sum; step_free only if all; worst footpath | Done | |
| Night mode: sunset or override; safety gets real time; night profile without user weights | Partial | Done for form input; saved `user_preferences.night_mode` (on/off) is never read |
| Metro/rail rule table, marked estimate (O6) | Done | |

### 10.4 / 10.5

| Item | Status | Note |
|---|---|---|
| Switch procedure (registry.json, comparison, staging) | Later (wk 6+) | /v1/models/status reads registry.json |
| export_feedback.py nightly to Drive | Later (wk 6+) | |

## Section 12 – Latency and fallbacks

| Budget row | Target | Configured timeout | Status |
|---|---|---|---|
| Conversation | 600 ms | 600 ms | Done (skipped for form) |
| Route planner | 400 ms | 400 ms | Done (cold OTP misses it: R3) |
| Last-mile + scoring | 500 ms | 500 ms shared by fork and finish | Done |
| Next-bus and What-if | 200 ms | 200 ms | Done (~8 ms on stubs) |
| Decision and explanation | 300 ms | 300 ms | Done |
| Total under 2 s | 2 s | deadline 1.8 s | Done: e2e (stubs) about 0.2 s; real OTP 0.75–0.93 s |

| Speed tip | Status |
|---|---|
| Batch calls | Done |
| Run last-mile and transit scoring in parallel | Done |
| Cache crowd/safety per segment and hour in Redis | Later (wk 6+) |
| Return ranked list first, stream explanation | Later |
| Keep OTP warm | Done (2026-11-15): one transit query at start-up; the route planner retries once with up to 1 s after a 400 ms timeout, inside the 1.8 s deadline (R3) |

| Fallback row | Status | Note |
|---|---|---|
| ML endpoint down/slow → stub + warning | Done | Hard 300 ms limit on the whole call; after a connection failure the server is left alone for 30 s (stubs answer at once) (B1) |
| Traffic API down → scheduled time + traffic_unavailable | Done | No traffic client, so always this path |
| LLM parse fails → clarify or sliders, llm_parse_failed | Done (2026-11-16) | No-LLM reading of "from X to Y", else one simple question; sliders still apply |
| LLM explanation fails / numbers mismatch → template | Partial | Template is always used; check comes with the LLM (wk 5) |
| No routes pass → closest options + failed limit | Done | |
| Live bus missing → headways, live_bus_missing | Done (2026-11-16) | Timetable departures + gaps from the departure list; reason_code estimate_from_schedule |
| OTP down → status error with retry message | Done | Verified with OTP stopped |

## Section 13 – Security and privacy

| Item | Status | Note |
|---|---|---|
| JWT access 15 min + refresh tokens | Done | Refresh jti whitelisted in Redis |
| Rate limit in deps.py | Done | |
| CORS limited to the app origin | Partial | Configurable list; defaults are localhost dev origins |
| Secrets only in .env | Done | .env git-ignored and untracked; the app refuses to start with the default or a <32-character JWT_SECRET unless DEMO_MODE=true and APP_ENV=dev (R6) |
| HTTPS in production | Later | No deployment yet |
| Store only phone_hash | Done | users has no phone column; logs show an 8-character hash prefix |
| Locations out of logs (rounded to 3 decimals) | Done (2026-11-15) | `RoundCoordinatesFilter` on the root handler cuts every lat/lon in every log line, uvicorn's access log included, to 3 decimals (R2) |
| crowd_feedback and route_choices carry no user id | Done | |
| Voice files expire in 24 h | Partial | URL expires; the file deletion job is never scheduled (R5) |
| Delete my data | Missing | |
| DPDP: consent, purpose, deletion | Missing | Nothing in the API |
| Label safety, crowd, seat chance, cab/auto fares as estimates | Done | `*_is_estimate` warnings and flags in every response |

## Section 15 – Test levels

| Level | Status | What exists |
|---|---|---|
| Unit | Done | 330 tests: filter, Pareto, normalisation, score, aggregate rules, sunset, schemas, stubs, route planner, last-mile, orchestrator wrapper. Next-bus rule, what-if offsets, peak windows and latest safe departure added 2026-11-16 |
| Contract | Done | 122 tests: stubs vs contracts/models, agent schemas current, fixtures vs schemas, plan fixtures equal the API shape |
| Integration | Done | 90 tests: agent chains with stubs, orchestrator graph, /v1/plan, auth, places, feedback, real OTP |
| Language (ML evaluation set) | Later (wk 4–5) | Needs the Conversation agent and the ML person's set |
| End-to-end | Done | Section 15 story: Metro + auto at Rs 120 removed, Bus 125 + walk rank 1, under 2 s |
| Explanation (every number in text is in the facts) | Partial | Facts and template texts tested in en/hi/mr; no general number-check test |
| API: auth, rate limit, retry with the same request_id | Done | |
| API: booking after plan expiry | Later (wk 5) | |
| CI pipeline (deploy/) | Missing | Tests run locally only |

## Section 16 – Week plan

| Week | Status | Detail |
|---|---|---|
| 1 | Done | Repo, schemas and export, model contracts, 7 stubs and model client, FastAPI + health + compose (Postgres, Redis), tables and feedback endpoint, auth and /v1/config, frontend fixtures. ML sign-off not recorded (see C1) |
| 2 | Done | OTP, routing_client, route planner and dedupe, load_gtfs and headways, last-mile with walking and fare stub, gazetteer and /v1/places/suggest, voice upload |
| 3 | Done | Scoring and aggregate rules, filter, Pareto, ranking, form-mode /v1/plan end to end on stubs, unit tests, orchestrator graph |
| 4 | Not started | Conversation agent (English), constraint parsing, clarification with Redis partial, Next-bus and What-If with peak_hours |
| 5 | Partial | Done early: preferences, en/hi/mr explanation templates. Open: LLM explanation with number check, ASR, translation, TTS, booking demo, alerts |
| 6+ | Not started | Real models, monitoring agent, Redis caching, latency tuning, Mumbai and Nashik (only city boxes exist), ranker |

## Section 18 checklist

| Item | Status | Note |
|---|---|---|
| Repo, folders and .env.example created | Done | Later-week files still missing (section 3) |
| Contracts signed off by both people | Partial | Files exist; no record of the ML person's approval (C1) |
| All stubs return the correct format and pass contract tests | Done | |
| Model client with fallback and model_call_log | Done | |
| Database migrations, seed and GTFS load working | Done | Migrations 0001–0003, `scripts/seed_db.py`, GTFS and headway loaders |
| Orchestrator runs end to end on stubs | Done | |
| Filter, Pareto and ranking covered by unit tests | Done | |
| Next-bus rule and What-If outputs working | Done (2026-11-16) | |
| Explanation numbers verified against facts in en, hi, mr | Partial | Template only |
| Feedback endpoint live; nightly export tested | Partial | Endpoint live; export later |
| Auth, rate limit and demo booking with the Demo label | Partial | Booking later (wk 5) |
| Latency under 2 seconds on the demo request | Done | |
| Open items O1–O7, M1, M2 closed | Partial | See below |

## Open items (section 17)

| Item | Status | Note |
|---|---|---|
| O1 Form input, same request_id for answers, partial kept 10 min | Done (2026-11-16) | |
| O2 /v1/book carries request_id | Partial | In BookingRequest schema and fixture; endpoint wk 5 |
| O3 Display fields | Done | Polyline is straight lines between stops, not OTP geometry |
| O4 metrics.safety_factors | Done | In code and contract; PR approval not recorded |
| O5 Warning code list | Partial | The 7 codes are defined. 6 extra `*_fallback` codes (orchestrator) and `fare_unknown` (2026-11-15) were added without agreement; live_bus_missing never emitted yet |
| O6 Rail crowd rule | Done | |
| O7 Support endpoints | Partial | auth, user, places, voice, admin done; booking and alerts wk 5 |
| M1 Items list in input order | Done (backend side) | Client checks schema and length; ML confirmation not recorded |
| M2 feature_list.json per model | Later (wk 6+) | |

---

## Bugs, risks, golden-rule issues and contract differences

### Bugs

| # | Where | Problem | Effect |
|---|---|---|---|
| B1 | `app/clients/model_client.py` | **Fixed 2026-11-15.** Was: `httpx.Timeout(0.3)` limited each connection phase, not the whole call (a refused `localhost` connection took 621 ms). Now the whole call runs in a worker thread under a hard MODEL_TIMEOUT_MS; MODEL_BASE_URL defaults to 127.0.0.1; after a connection failure the server is held for 30 s. Finding: on this PC a Python connect to a closed loopback port hangs until its timeout instead of being refused, so without the hold every call would cost 300 ms | Tests: a refused connection and a slow server fall back in < 350 ms. With USE_STUB_FARE=false and no ML server the first call per 30 s still pays 300 ms (last_mile may fall back once); set USE_STUB_FARE=true locally until the ML server runs |
| B2 | `Makefile`, `tasks.ps1` | **Fixed 2026-11-15.** `scripts/seed_db.py` and `scripts/run_demo.py` exist (both were already wired in Makefile and tasks.ps1) | `seed` is idempotent (tested on the docker DB); `demo` verified against the running API |
| B3 | `app/agents/last_mile/accessibility.py` | **Fixed 2026-11-15** (table): migration 0003 creates `osm_walkways` (tags jsonb, geom LineString 4326, GiST index) and the `OsmWalkway` model | Still no OSM data loaded, so accessibility stays unknown until a loader exists |
| B4 | `app/agents/orchestrator/timing.py` (by design, documented) | A timed-out agent keeps running in its worker thread and can use clients after they were closed (`WinError 10038` seen) | Log noise and wasted work after timeouts |

### Risks

| # | Risk | Where |
|---|---|---|
| R1 | **Fixed 2026-11-15.** A paid leg with no price at all now makes the journey's cost unknown: `total_cost_inr` holds only the priced legs, `cost_is_estimate` is true, warning `fare_unknown`; the filter fails max_cost_inr only when the known part exceeds it; Pareto neither drops nor favours it; it is ranked after every known-cost journey, never "cheapest", and the explanation says "fare not known" | `scoring/aggregate.py Cost`, `ScoredJourney.cost_known` (internal, not in the contract), `decision/filter.py`, `pareto.py`, `ranker.py`, `explain.py` |
| R2 | **Fixed 2026-11-15** for locations: every lat/lon in every log line is cut to 3 decimals (`core/logging.py RoundCoordinatesFilter`). The search text `q=` is still logged | uvicorn.access via `core/logging.py`; GET /v1/places/suggest |
| R3 | **Fixed 2026-11-15.** `RoutingClient.warm_up()` sends one transit query in the background at start-up (`app/main.py`); the route-planner node retries once with up to BUDGET_ROUTE_PLANNER_RETRY_MS (1000) after a 400 ms timeout, cut to the time left before the 1.8 s deadline | `orchestrator/nodes.py _route_planner`; tests with a cold fake OTP |
| R4 | **Fixed 2026-11-15.** POST /v1/feedback needs the Bearer token (401) and allows 20 calls per hour per user (429); crowd_feedback rows still carry no user id. Frontend note in `tests/fixtures/README.md` | `api/routes_feedback.py`, `api/deps.py feedback_rate_limit` |
| R5 | Voice files are never deleted (job exists, no worker in docker-compose) – personal data kept beyond 24 h | `data/voice_store.py`, docker-compose.yml |
| R6 | **Fixed 2026-11-15.** `create_app` raises unless DEMO_MODE=true and APP_ENV=dev when JWT_SECRET is `change-me` or shorter than 32 characters (`Settings.startup_problems`) | `core/config.py`, `app/main.py` |
| R7 | With DEMO_MODE=false the real OTP is written to the log in plain text (documented TODO until SMS exists) | `api/routes_auth.py:113` |
| R8 | No retention jobs: plan_requests (90 days), plan_results (24 h) and model_call_log grow forever | – |
| R9 | No Dockerfile, no api/worker/ml-profile services in docker-compose, no CI | section 14 |
| R10 | LangGraph imports a compiled library (`ormsgpack`) that Smart App Control blocks. A placeholder makes import work; any future checkpointer would fail on this PC | `orchestrator/_compat.py` |
| R11 | Weather is always null and holidays/auto stands/fare rules are empty, so models see fewer features than the contracts allow | weather_client, missing loaders |

### Golden rules

| Rule | Status | Note |
|---|---|---|
| 1. Never depend on a trained model | Kept | Every model has a stub; all 7 tested |
| 2. Deterministic routing/filter/scoring/ranking; LLM only parses and words | Kept | No LLM in the code yet |
| 3. contracts/ change only by a PR both approve | **Not evidenced** | contracts/agents changed in direct commits to `main` (e.g. `53c7d3a`, `c106ea7`); no PR or approval record |
| 4. A failed model/API/LLM never kills a request | Kept | R1 and B1 fixed 2026-11-15 |
| 5. Conventions (+05:30, _m/_min/_inr, prefixes, en/hi/mr, model_version) | Kept | Times are normalised to +05:30 rather than rejected |

### Code differs from the contracts or the documents

| # | Difference | Kind |
|---|---|---|
| C1 | No sign-off record for contracts/models and contracts/agents | Process |
| C2 | Additions after Document 2: next_departures, accessibility.is_known, polyline and display fields, safety_factors, error, clarification_question, latest_safe_departure | Additive, optional (allowed) but not approved on record |
| C3 | Route planner returns `list[Journey]`, not `{candidates, engine, engine_version}` | Internal interface |
| C4 | 6 new warning codes (`*_fallback`) beyond the O5 list | Additive; the app shows a generic banner |
| C5 | **Fixed 2026-11-15:** migration 0002 adds `included_km` and `max_fare` (nullable) to fare_rules; load_fares.py is still to come | Schema |
| C6 | Polyline is straight lines between stops, not OTP leg geometry (guide section 6) | Display |
| C7 | /v1/plan responses send every field (nulls included); the frontend fixtures were regenerated to match on 2026-11-15 | Shape now in sync |
| C8 | Persisting the plan is synchronous in the route, not "asynchronously" (section 8 step 8) | Behaviour; about 10–20 ms |

---

## Summary

- **Weeks 1–3 are done.** The form request runs end to end through LangGraph on real OTP in under 1 s, and the section 15 story passes as an automated e2e test. Configuration (section 4), tables (section 5), validators (section 7) and the orchestrator design (section 8) match the guide.
- **Next by plan:** week 4 (Conversation agent, Next-bus/What-If, Redis partial parse), then week 5 (booking, alerts, LLM explanation, ASR/TTS).
- **Fixed on 2026-11-15:** B1 (hard model timeout + 30 s hold), B2 (seed_db.py, run_demo.py), B3 (osm_walkways table), R1 (unknown fare never Rs 0), R2 (coordinates rounded in every log line), R3 (OTP warm-up and route-planner retry), R4 (feedback needs a token, 20/hour), R6 (JWT secret guard), C5 (fare_rules columns). Suite: 571 tests, ruff and mypy clean.
- **Still open regardless of week:** R5/R8 and "Delete my data" (retention and privacy), R7 (plaintext OTP in the log outside demo mode), the OSM loader for osm_walkways, load_fares.py, and a contract sign-off record (golden rule 3). Locally, with no ML server running, set USE_STUB_FARE=true to avoid one 300 ms fare call per 30 s.
