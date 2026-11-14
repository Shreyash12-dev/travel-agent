# Routing data (not in Git)

OpenTripPlanner 2 reads everything in this folder (Backend Guide sections 2 and 11). Only the two
JSON config files are committed; map, GTFS and graph files are ignored by `.gitignore`.

| File | What | In Git |
|------|------|--------|
| `build-config.json` | which OSM files to read, time zone (Asia/Kolkata) | yes |
| `router-config.json` | query defaults: walk speed, max direct-street duration, API timeout | yes |
| `pune.osm.pbf` | OSM extract for Pune (D3 from the ML person's Drive) | no |
| `*.gtfs.zip` | GTFS feeds (D1); none yet, so only WALK and CAR work | no |
| `graph.obj` | the built graph, written by `--build --save`; rebuild when configs or data change | no |

## Commands (PowerShell, from the repo root)

```powershell
# (a) build the graph once and save it as routing/graph.obj (needs about 3 GB of RAM)
docker compose run --rm --no-deps otp --build --save

# (b) serve the saved graph on http://localhost:8080
docker compose up -d otp
docker compose logs -f otp            # wait for "Grizzly server running"

# smoke test: walking and car durations Hinjewadi -> Swargate
python scripts/test_otp.py
```

GraphQL endpoint: `POST http://localhost:8080/otp/gtfs/v1`; browser IDE at
`http://localhost:8080/graphiql`. The Python door to it is `app/clients/routing_client.py`.

A `graph.obj` loads only in the exact OTP build that wrote it. The compose file uses the `latest`
image tag; after `docker compose pull`, rebuild the graph (step a).
