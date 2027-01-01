---
name: verify-salon-studio
description: Drive the real Salón Studio web portal (Next.js) end to end against an isolated core-api + whatsapp-broker with seed data, to prove CRM, cotizador, ambientación, B04 and WhatsApp-simulator behavior the way a user does. Use when you need evidence that a UI/API change works in the running app, not just in unit tests.
---

# Verify Salón Studio

The surface a user touches is the **web portal** (`apps/web`, Next.js) on top of **core-api** (FastAPI) and **whatsapp-broker** (FastAPI). There are also public pages without a session: B04 at `/propuesta/<token>` and the host's access page at `/anfitrion/acceso/<token>`. The reception app (`apps/mobile`, Expo) runs here as its web build: same screens and rules as on the phone, but not the phone's camera, keychain or storage. The ai-pipeline (GPU) stays out: renders are fake (`E2E_FAKE_RENDER=1`) and the LLM is fake (`E2E_FAKE_LLM=1`).

Everything runs from the repo root in **Git Bash** on Windows or **bash** on Linux and macOS (Claude VMs included). Set up first with `bash scripts/setup.sh`. Answer in Spanish; MrM reads the evidence.

## Launch

```bash
bash .claude/skills/verify-salon-studio/verify.sh up
```

- Starts PostgreSQL and Redis with `scripts/deps.sh`: the `db`, `redis` and `storage` containers when Docker is running, native PostgreSQL and Redis otherwise. In claude.ai it uses the native ones plus a Docker `storage`. Without Docker there is no S3 `storage`, so photo uploads and QR passes fail; every other feature works.
- Then starts four servers:
  - core-api on **8011** (recreates the `salon_e2e` database with migrations and the seed),
  - broker on **8014** (WhatsApp simulator, fake LLM),
  - web on **3011** (proxies `/api/v1` to 8011, build folder `.next-verify`),
  - the reception app on **3012** (exported from `apps/mobile`, calls 8011 directly).
- Last, it opens the control-salon Chromium (`control-salon.mjs start`, CDP on 9333). That browser stays alive between commands until `down`.
- Ready = it prints `LISTO: web http://localhost:3011 …`, which means `/login` already answers and the browser is up. Allow about 3–4 min the first time, while Next compiles.
- Each `up` starts from a fresh database. Everything an earlier run made is gone.

**Isolation:** the ports do not collide with `npm run dev` (3000) or Playwright (8001/8004/3001/3002). But Playwright and this instance **share the `salon_e2e` database**. Never run `npx playwright test` while this instance is up: Playwright recreates the database. `up` refuses to start if any of its ports is taken.

## Doctor (read-only; run it first whenever something looks off)

```bash
bash .claude/skills/verify-salon-studio/verify.sh doctor
node .claude/skills/verify-salon-studio/control-salon.mjs doctor
```

`verify.sh doctor` checks three things: each port is still owned by the PID that `up` recorded, `/health` answers on the API and the broker, and `/login` answers on the web. It also logs in as Mariana through the web proxy and expects 200. `control-salon doctor` checks that the live browser answers too. Exit code 0 means the instance is worth driving. Logs are in `.verify-run/{api,broker,web,door}.log`.

## Drive

**Everything goes through the `control-salon` CLI** (`control-salon.mjs`). Do not use the built-in browser (`mcp__Claude_Browser__*`) or ad-hoc Playwright scripts. Each Bash call is a fresh shell, so start each one with the alias:

```bash
cs() { node .claude/skills/verify-salon-studio/control-salon.mjs "$@"; }
cs login mariana
cs goto /crm
cs click --role button --name "Nuevo lead" --exact
cs snapshot --within "Nuevo"
```

The header of `control-salon.mjs` lists every command. [features/README.md](features/README.md) explains them: selectors, `select` for a native `<select>`, the app's confirmation dialogs (`role=alertdialog`), `upload`, `reload`, the simulator, `open-link`, and `api-get`/`api-post` with `--as`, `--expr` and `--open`.

Seed users (password `salon2026`, from `services/core-api/app/seed.py`). Each has its `cs login` name:
- **Mariana** (ADMIN, tenant 1), `mariana`: `mariana@salon-studio.example`
- **Carlos** (SALES, tenant 1), `carlos`: `carlos@salon-studio.example`
- Tenant 2 admin, `admin2`: `admin@hacienda-demo.example`
- The platform owner (`plataforma@salon-studio.example`) must enroll TOTP first; avoid this account unless the change is in /plataforma. [acceso.md](features/acceso.md) enrolls it from the web and saves the secret in `.verify-run/platform.json`; after that, `cs login plataforma` and `--as plataforma` pass the TOTP on their own. `cs module` enrolls it by API, so run [acceso.md](features/acceso.md) before any `cs module`.

Use stable handles, the ones the existing specs already rely on: ARIA region names, button text and route paths. Each feature file in `features/` lists its own.

Some pages need an earlier step to get to them:
- **B04:** send a quotation by WhatsApp to a simulator phone. Then `cs open-link <tel> propuesta` opens the link without a session and never prints it.
- **Host access:** register the deposit. The link travels in the WhatsApp message; the lead's history in A03 stores it masked (`•••`), but the simulator inbox keeps it, so `cs open-link <tel> anfitrion` opens it. Without a channel, ADMIN's "Reenviar acceso" in A03 shows "Copiar enlace", and `cs api-post /leads/<id>/host-access/resend --open "d => d.url"` opens a fresh link without printing it. See [propuesta-b04.md](features/propuesta-b04.md).

## Evidence

Save proof under `docs/capturas/<sprint>/` when MrM asked for screenshots. Otherwise save it under `.verify-run/evidencia/`. Cleanup leaves both folders alone.

A proof must show four things:
1. **The action through the real user path**: clicks in the portal, the simulator for WhatsApp. Never internal setters, never test-only endpoints.
2. **The resulting state on screen**: a `cs snapshot` excerpt or a `cs screenshot`.
3. **The side effect**, checked with `cs api-get … --as <same user>`. For example, the lead stage from `GET /api/v1/crm/leads/{id}`, or the stored messages from `GET /api/v1/whatsapp/leads/{id}/conversation`.
4. **The command and the output** you got. control-salon appends both, masked, to `.verify-run/evidencia/control-salon/transcript.log`.

Use demo seed data for screenshots MrM will review, never data generated by Playwright runs.

## Cleanup

```bash
bash .claude/skills/verify-salon-studio/verify.sh down
```

It first closes the control-salon browser (`control-salon.mjs stop`). Then it kills only the process trees whose PIDs `up` recorded, never processes by name. It leaves the containers up, because other work uses them. The logs and `.verify-run/evidencia/` stay. Run `down` after every failed attempt too.

## Features

See [features/README.md](features/README.md). A proof that drives one convenient entry point is incomplete when the map lists others.
