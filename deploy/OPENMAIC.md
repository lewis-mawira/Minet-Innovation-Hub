# Setting up OpenMAIC (the AI course generator)

OpenMAIC is a separate open-source project, [THU-MAIC/OpenMAIC](https://github.com/THU-MAIC/OpenMAIC). Minet runs
**version 1.5.0 unmodified**: nothing in OpenMAIC's code is changed. Only two configuration files are specific to Minet
(templates in `deploy/openmaic/`). Minet talks to it over HTTP; employees never use it directly.

It is optional: without it the studio shows course generation as unavailable, and courses can still be written by hand
or imported from an OpenMAIC export archive.

## What it needs

- Node 20 or newer and `pnpm` (`npm install -g pnpm`)
- PostgreSQL 16 (a normal install is fine; Docker is not needed)
- The narration voice running (`voice/README.md`), because OpenMAIC's narration slot points at it
- An AI model endpoint and key (the office gateway, and/or a Google Gemini key)

## Install

1. Get the code, next to the Minet folder rather than inside it:
   ```
   git clone https://github.com/THU-MAIC/OpenMAIC.git
   cd OpenMAIC
   git checkout 20dad2c            (the version Minet was built and tested with, 1.5.0)
   pnpm install
   ```
2. Create its database. In PostgreSQL (as an administrator):
   ```
   CREATE ROLE openmaic LOGIN PASSWORD 'choose-a-password';
   CREATE DATABASE openmaic OWNER openmaic;
   ```
   OpenMAIC creates its own tables the first time it starts; there is nothing to import.
3. Configuration: copy `deploy/openmaic/env.local.example` to `.env.local` and `deploy/openmaic/openmaic.yml.example`
   to `openmaic.yml`, both inside the OpenMAIC folder. Fill in the database password, the keys and the gateway address.
4. Build it once: `pnpm build`
5. Start it, listening on this machine only:
   ```
   pnpm exec next start -H 127.0.0.1 -p 3000
   ```
   (`deploy/start-stack.ps1 -OpenMaicDir <folder>` does this for you.)

## Connect Minet to it

In Minet's `backend\.env`:

```
OPENMAIC_BASE_URL=http://127.0.0.1:3000
```

Restart the Minet API and worker. In the course studio, the *Material & AI* tab stops saying generation is unavailable.

## Keep it private

OpenMAIC has no accounts. Anyone who can open its port can read and delete everything in it, so it must listen on
127.0.0.1 only (as above) and never be published through the reverse proxy. If you must expose it, set `ACCESS_CODE` in its
`.env.local` and the same value as `OPENMAIC_ACCESS_CODE` in Minet's `.env`.

## Upgrading

Do not upgrade OpenMAIC casually: Minet reads its output format. Test a generation on a copy first.
