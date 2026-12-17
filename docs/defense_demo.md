# Linqo defense · ICT4401-ENG-1 · December 18, 2026

Plan for 30 minutes. Present the [approved eight slides](presentation.pdf) for five minutes, demonstrate the running system for ten, then allow about five minutes of questions per student. The slides retain December 16 measurements. Give the latest totals from the matching [main push](https://github.com/vesta-12/Linqo/actions/workflows/ci.yml?query=branch%3Amain+event%3Apush) separately.

## Before the audience arrives

Use a dedicated local project with no user data. Warm the images and check the ports first. In a **new checkout only**, run `python3 scripts/init_local_env.py` and `python3 scripts/init_storage_env.py`. Before first startup set these non-secret values in the generated .env, replacing any existing settings with the same names. Preserve the generated credentials. The release demo checkout already has these settings. Do not reuse its project name in another checkout on the same machine.

```dotenv
COMPOSE_PROJECT_NAME=linqo-defense-171226
RABBITMQ_MANAGEMENT_PORT=15687
LINQO_HTTP_PORT=18087
PUBLIC_BASE_URL=http://127.0.0.1:18087
GRAFANA_PORT=13087
```

Run from the root. Keep two terminals open. Use `docker compose up` for attached startup or the detached equivalent below. Wait for 12 healthy services and four successful initialization exits. Keep the same environment between restarts. Never remove volumes for a rehearsal.

```sh
docker compose config --quiet
docker compose up -d
docker compose ps -a
curl -fsS http://127.0.0.1:18087/readyz
curl -fsS http://127.0.0.1:18087/api/v1/status
```

Optional charts can start after the core stack. Prometheus stays on the internal network. Open [Grafana](http://127.0.0.1:13087) and [System](http://127.0.0.1:18087/system) in separate tabs.

```sh
bash scripts/full_compose.sh -f docker-compose.grafana.yml up -d --no-deps prometheus grafana
```

## Presentation · 0–5 minutes

Sofiya introduces the user journey, nginx and asynchronous boundaries. Darya traces a click, transaction and report snapshot. Evgeniy presents monitoring and the measured failure windows. Close with team contributions and the limits of a single host.

## Live demonstration · 5–15 minutes

| Elapsed demo time | Speaker | What the audience sees |
|---|---|---|
| 0–2 min | Sofiya | Repeat the startup and status commands on the warm stack. In [Links](http://127.0.0.1:18087/links) create https://example.org/linqo and copy the eight-character code. Show 201 and both identities through nginx using the commands below. |
| 2–4 min | Darya | Show 302 without following the destination, then [Analytics](http://127.0.0.1:18087/analytics). Explain why committed counts can lag. In [Reports](http://127.0.0.1:18087/reports), generate a CSV for that code. Use the Network panel to show 202, job ID, status and completed download. Compare CSV daily counts with the frozen snapshot. |
| 4–6 min | Evgeniy | Show independent monitoring. Run the API experiment, point out the surviving identity, any errors, explicit degraded state and return of the stopped instance. |
| 6–8 min | Evgeniy and Darya | Run the primary experiment. Identify old and new primary, gap between successful writes, secondary rejoin, verified reads and click bounds. Wait for recovery. |
| 8–10 min | All three | Show System up, the green aggregate followed by the image artifact at the merge SHA, then each student's [commits, PRs and review links](abet_evidence.md). |

In the second terminal enter the actual code when prompted. The four reads must succeed. Watch for both served_by values. Each redirect is a real event.

```sh
base=http://127.0.0.1:18087
printf 'Short code? '
read -r code
for i in 1 2 3 4; do curl -fsS "$base/api/v1/links/$code"; echo; done
for i in 1 2 3; do curl -sS -o /dev/null -D - "$base/r/$code"; done
curl -fsS "$base/api/v1/links/$code/analytics"
```

For an independent repeat, `python3 tests/e2e/check_stack.py http://127.0.0.1:18087` checks 201, both identities on real link responses, five 302s, five processed clicks, 202, completion, CSV and monitoring. It creates a separate link and job.

### Failure runs on the disposable project only

Check the Compose project and port. Stop if either differs. Run one experiment at a time. The scripts stop one API or kill the detected MongoDB primary and attempt restoration. Keep all evidence, including failed runs. Show [prior timelines](failure_experiments.md) explicitly as historical if recovery takes longer than the slot.

```sh
docker compose ls
docker compose ps -a
python3 tests/experiments/failure_experiments.py api --project linqo-defense-171226 --base-url http://127.0.0.1:18087
```

Check the exit status and wait for System to return to up before continuing.

```sh
python3 tests/experiments/failure_experiments.py mongodb --project linqo-defense-171226 --base-url http://127.0.0.1:18087
docker compose ps -a
curl -fsS http://127.0.0.1:18087/api/v1/status
```

Two of three voting members can elect a new primary. Majority writes pause during election and cannot be confirmed without a majority. This favors consistency over write availability during a partition. The experiment stops a process. It measures a client-visible success gap, which also includes discovery and request latency. nginx can maintain partial service with transient errors and avoids replaying unsafe writes.

## Individual questions · 15–30 minutes

- Sofiya shows the confirmed publish path, the same-key test and what a lost publisher confirmation means.
- Darya shows the atomic marker and counters, the expiring lease, snapshot hash and deterministic MinIO key.
- Evgeniy shows freshness checks, failed-response rejection, recovery evidence and the five-job CI gate.

## Verify the submission

Use a Git checkout with GitHub CLI access. Compare the tag, main merge at release, CI head and archive comment. The release ZIP is named `Serbina_Ivaikina_Kurlykov_Final.zip`. Run the archive commands in its containing directory.

```sh
git fetch origin main --tags
git rev-parse 'v1.0-final^{commit}' origin/main
git log --graph --oneline --max-count=15 v1.0-final
git shortlog -sn v1.0-final
gh pr view 11 --web
gh run list --workflow ci.yml --branch main --event push --commit "$(git rev-parse 'v1.0-final^{commit}')"
```

```sh
unzip -tq Serbina_Ivaikina_Kurlykov_Final.zip
unzip -z Serbina_Ivaikina_Kurlykov_Final.zip
shasum -a 256 Serbina_Ivaikina_Kurlykov_Final.zip
```

After the demonstration, `docker compose stop` stops the core without deleting volumes. With optional charts use `bash scripts/full_compose.sh -f docker-compose.grafana.yml stop`. Sofiya handles the university upload separately.
