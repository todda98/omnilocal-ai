# Third-Party License Inventory (Core AGPL-3.0 Audit)

Generated automatically by `scripts/generate_license_inventory.py` from Core lockfiles:
- `backend/requirements.lock` + `backend/requirements-audio.lock` (Python Core)
- `frontend/package-lock.json` (direct production npm dependencies)

All Core runtime dependencies must remain compatible with **GNU AGPL-3.0-only**.
Optional model weights (GGUF / Whisper / Flux / Piper) are downloaded separately by the user
under their respective upstream model licenses and are not redistributed inside this repository.

## Summary

- **Python locked packages:** 44
- **Frontend direct production packages:** 17
- **Detected AGPL-3.0 incompatibilities:** 0

## Frontend Direct Production Dependencies (`frontend/package-lock.json`)

| Package | Version | License | AGPL-3.0 Status |
|---|---:|---|---|
| `@capacitor/android` | `8.5.3` | MIT | `compatible` |
| `@capacitor/core` | `8.5.3` | MIT | `compatible` |
| `@capacitor/local-notifications` | `8.3.1` | MIT | `compatible` |
| `@mlc-ai/web-llm` | `0.2.89` | Apache-2.0 | `compatible` |
| `@tailwindcss/typography` | `0.5.20` | MIT | `compatible` |
| `@tailwindcss/vite` | `4.3.3` | MIT | `compatible` |
| `jsqr` | `1.4.0` | Apache-2.0 | `compatible` |
| `katex` | `0.19.1` | MIT | `compatible` |
| `lucide-react` | `1.57.0` | ISC | `compatible` |
| `qrcode` | `1.5.4` | MIT | `compatible` |
| `react` | `19.3.0` | MIT | `compatible` |
| `react-dom` | `19.3.0` | MIT | `compatible` |
| `react-markdown` | `10.1.0` | MIT | `compatible` |
| `rehype-katex` | `7.0.1` | MIT | `compatible` |
| `remark-gfm` | `4.0.1` | MIT | `compatible` |
| `remark-math` | `6.0.0` | MIT | `compatible` |
| `tailwindcss` | `4.3.3` | MIT | `compatible` |

## Backend Locked Dependencies (`backend/requirements*.lock`)

| Package | Version | License | AGPL-3.0 Status |
|---|---:|---|---|
| `annotated-doc` | `0.0.7` | MIT | `compatible` |
| `annotated-types` | `0.8.0` | MIT | `compatible` |
| `anyio` | `4.16.0` | MIT | `compatible` |
| `attrs` | `26.1.0` | MIT | `compatible` |
| `av` | `19.0.2` | BSD-3-Clause | `compatible` |
| `certifi` | `2026.11.20` | MPL-2.0 | `compatible` |
| `cffi` | `2.1.1` | MIT-0 | `compatible` |
| `click` | `8.5.1` | BSD-3-Clause | `compatible` |
| `cryptography` | `50.0.2` | Apache-2.0 OR BSD-3-Clause | `compatible` |
| `fastapi` | `0.165.0` | MIT | `compatible` |
| `h11` | `0.16.0` | MIT | `compatible` |
| `httpcore` | `1.0.9` | BSD-3-Clause | `compatible` |
| `httpcore2` | `2.18.1` | BSD-3-Clause | `compatible` |
| `httptools` | `0.9.0` | MIT | `compatible` |
| `httpx` | `0.29.0` | BSD-3-Clause | `compatible` |
| `httpx2` | `2.18.1` | BSD-3-Clause | `compatible` |
| `idna` | `3.20` | BSD-3-Clause | `compatible` |
| `jsonschema` | `4.26.0` | MIT | `compatible` |
| `jsonschema-specifications` | `2025.9.1` | MIT | `compatible` |
| `mcp` | `2.3.0` | MIT | `compatible` |
| `mcp-types` | `2.3.0` | MIT | `compatible` |
| `numpy` | `2.5.5` | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | `compatible` |
| `opentelemetry-api` | `1.45.2` | Apache-2.0 | `compatible` |
| `pillow` | `13.0.0` | MIT-CMU | `compatible` |
| `psutil` | `7.2.2` | BSD-3-Clause | `compatible` |
| `pycparser` | `3.12` | BSD-3-Clause | `compatible` |
| `pydantic` | `2.14.4` | MIT | `compatible` |
| `pydantic-core` | `2.50.5` | MIT | `compatible` |
| `python-dotenv` | `1.2.4` | BSD-3-Clause | `compatible` |
| `python-multipart` | `0.0.34` | Apache-2.0 | `compatible` |
| `pywin32` | `312` | PSF | `compatible` |
| `pyyaml` | `6.0.4` | MIT | `compatible` |
| `referencing` | `0.37.0` | MIT | `compatible` |
| `rpds-py` | `2026.9.1` | MIT | `compatible` |
| `safetensors` | `0.8.0` | Apache Software License | `compatible` |
| `sse-starlette` | `4.0.0` | BSD-3-Clause | `compatible` |
| `starlette` | `1.10.0` | BSD-3-Clause | `compatible` |
| `truststore` | `0.10.5` | MIT | `compatible` |
| `typing-extensions` | `4.16.0` | PSF-2.0 | `compatible` |
| `typing-inspection` | `0.4.5` | MIT | `compatible` |
| `uvloop` | `0.24.0` | Declared in wheel metadata | `review` |
| `watchfiles` | `1.3.0` | MIT | `compatible` |
| `websockets` | `17.4` | BSD-3-Clause | `compatible` |
| `yt-dlp` | `2026.12.12` | Unlicense | `compatible` |
