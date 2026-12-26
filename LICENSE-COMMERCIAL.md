# Commercial License — OmniLocal AI

Copyright (c) 2026 Matteo Todaro (`todda98`, `github.com/todda98/omnilocal.ai`). All rights reserved.

OmniLocal AI uses an **Open-Core + Dual-License** model:

1. **Open-Source Core — GNU Affero General Public License v3.0 (AGPL-3.0)**
   The public repository (`todda98/omnilocal.ai`) is licensed under [AGPL-3.0](LICENSE).
   It includes the clean local AI core: local chat, local GGUF / Strata & external API LLM providers, SSE streaming, voice (STT/TTS/Omni), OpenAI-compatible chat gateway (`/v1/models`, `/v1/chat/completions`), system settings, backup, and quick start.
   You may inspect, self-host, modify, and redistribute the open-source core under AGPL-3.0 terms, provided that any modified version offered as a network service makes its complete corresponding source code available under AGPL-3.0 and preserves attribution.

2. **Commercial License & OmniLocal Pro Modules (`omnilocal_pro/`)**
   A separate commercial license is required if you wish to:
   - Embed, white-label, rebrand, or redistribute OmniLocal AI inside a proprietary product or closed-source service.
   - Operate a hosted commercial SaaS or multi-tenant deployment using OmniLocal AI without AGPL-3.0 source-disclosure obligations.
   - Access, deploy, or redistribute private **OmniLocal Pro** modules (`omnilocal_pro/`):
     - Domain agents, autonomous scheduler, PC Computer-Use agent & vertical connectors
     - App Factory & internal Personal OS micro-apps (`programs/`, Finance/Expense Tracker, Pantry, Training)
     - Image generation studio & advanced media pipelines (`media_engine`, `direct_engine`, prompt enhancer)
     - Multi-device Projects workspaces, semantic Memory v2 / RAG, external integrations (Email, Google, Health), Extensions/MCP, Device Bridge & Mesh Relay

## AGPL-3.0 vs. Commercial License

| Use Case | AGPL-3.0 (Free) | Commercial License |
| :--- | :---: | :---: |
| Personal local self-hosting (Chat, Models, Voice) | ✅ | — |
| Educational / academic research | ✅ | — |
| Public open-source fork (AGPL-3.0 source disclosed) | ✅ | — |
| Closed-source SaaS / paid hosting | ❌ | ✅ Required |
| White-label / rebranding / proprietary embedding | ❌ | ✅ Required |
| Private OmniLocal Pro modules (`omnilocal_pro/`) | ❌ | ✅ Included by tier |

## Licensing Tiers & Fees

Commercial fees are **quoted on request** based on deployment scope (seats, active nodes, hosted users, or white-label rights):

- **Indie / Startup** — single closed-source product or small team deployment with selected Pro modules.
- **Commercial SaaS / White-Label** — hosted multi-user service with rebranding rights and AGPL-3.0 exemption.
- **Enterprise / Custom** — dedicated SLA, private on-premise bundles, custom domain agents, and priority integration support.

*Contact the maintainer for current pricing and written license terms.*

## Trademark Notice

The names **OmniLocal**, **OmniLocal AI**, and the OmniLocal AI logo/visual identity remain the exclusive property of the maintainer (`todda98`). The AGPL-3.0 license grants rights to the open-source code only, not to brand trademarks. Third-party forks and redistributed builds must not imply official affiliation, sponsorship, or endorsement.

## Contact

- **GitHub:** [todda98/omnilocal.ai](https://github.com/todda98/omnilocal.ai) (open an issue or reach out via the maintainer profile)
- **Official licensing email:** `licensing@worldfin.space` *(placeholder — official OmniLocal licensing address to be confirmed)*
