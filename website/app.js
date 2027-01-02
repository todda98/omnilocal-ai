(() => {
  "use strict";

  const REDUCED_MOTION = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  const I18N = {
    en: {
      "meta.title": "Omniko, Your Personal Assistant",
      "meta.description":
        "Omniko is your 100% local personal assistant for Windows, Linux, and Android. Unify llama.cpp, Strata, Ollama, LM Studio, or vLLM with voice, vision, built-in apps, and zero telemetry.",
      "a11y.skip": "Skip to content",

      "nav.home": "Home",
      "nav.idea": "The Idea",
      "nav.journey": "Tour",
      "nav.showcase": "Showcase",
      "nav.features": "Pillars",
      "nav.core": "Core vs Pro",
      "nav.beta": "Pro Beta",
      "nav.download": "Download",
      "nav.backToTop": "Back to top",
      "nav.github": "GitHub Repository",

      "hero.badge": "v3.2 · omniko.space · 100% Local · Zero telemetry",
      "hero.title": "Omniko.<br>Your Personal Assistant.",
      "hero.subtitle":
        "Omniko is not another cloud model, it is the local workspace that brings all your models together. Combine text, live voice, photos, video, built-in apps, and isolated memory on your own PC and Android, with zero terminal required.",
      "hero.meta1": "Offline Ed25519 licensing",
      "hero.meta2": "SHA-256 verified releases",
      "hero.meta3": "Linux (x64) & Docker ready",
      "hero.windowLabel": "Omniko · 127.0.0.1 · Local & Private",
      "hero.windowStatus": "Offline Ready",
      "hero.scrollCue": "Why Omniko exists",

      "idea.eyebrow": "The Idea",
      "idea.title": "Not a model. The home for all your local models.",
      "idea.subtitle":
        "Running local models shouldn't mean juggling five separate tools or living inside a blank chat box. Omniko connects every model you choose into one calm personal assistant built around your daily life.",
      "idea.c1.tag": "Cloud Assistants",
      "idea.c1.title": "Convenient, but you don't own them.",
      "idea.c1.desc":
        "Memory, voice, and apps are handy, until your health notes, habits, documents, and personal life live on someone else's servers under shifting rules.",
      "idea.c2.tag": "Raw Local Chat UIs",
      "idea.c2.title": "Private, yet still an empty shell.",
      "idea.c2.desc":
        "Fine for chatting with a single LLM, but you start from zero every time: no health tracking, no built-in apps, no live voice companion, and hours of CLI setup.",
      "idea.c3.tag": "Omniko",
      "idea.c3.title": "All your local models, one personal assistant.",
      "idea.c3.desc":
        "Unify text, live voice, audio, photos, video, isolated domain agents, and ready-made apps, powered by the local engines you choose, strictly on your hardware.",

      "cta.windows": "Download for Windows (.exe)",
      "cta.windowsMeta": "x64 standalone · Atomic updates",
      "cta.android": "Download Android (.apk)",
      "cta.androidMeta": "Signed Release R8 · LiteRT-LM & Relay",
      "cta.storeNote": "<strong>Microsoft Store (MSIX — Microsoft-signed, zero SmartScreen) coming soon.</strong> On direct <code>.exe</code> installs, if Windows SmartScreen appears click <em>More info → Run anyway</em>.",

      "journey.eyebrow": "System Walkthrough · 01 / 06",
      "journey.title": "Inside Omniko v3.2.",
      "journey.subtitle":
        "Explore real screenshots from a clean v3.2 local install. Click any step, tilt the preview, or open full screen.",
      "journey.auto": "Auto",
      "journey.hint": "Click any step, use arrow keys, or click the screen to zoom",
      "j.s1.title": "Smart Setup & System Readiness.",
      "j.s1.desc":
        "Pick text, voice, images, or full multimodal — Omniko automatically checks GPU/VRAM, free disk, local LLM, offline voice, and API token security.",
      "j.s1.label": "01 / 06 · Smart Setup & Readiness",
      "j.s2.title": "My Space — Personal Command Cockpit.",
      "j.s2.desc":
        "Your daily command center: Morning Briefing audio, Today's Plan + 1-click Wear Today outfit, 72-hour Action Checklist, Energy rings, and 7-Day Rhythm chart.",
      "j.s2.label": "02 / 06 · My Space Cockpit",
      "j.s3.title": "Omniko Relay — Fixed HTTPS URL (No VPN).",
      "j.s3.desc":
        "Reach your PC anywhere via https://relay.omniko.space/r/<id> with 1-click QR pairing, instant revocation, zero prompt storage, and automatic Privacy Lock protection.",
      "j.s3.label": "03 / 06 · Omniko Relay Live",
      "j.s4.title": "Built-in Apps & Sandboxed App Factory.",
      "j.s4.desc":
        "Wardrobe, Journal, Calendar, Health, Pantry, Workout Pro, and CAD/PCB — plus custom mini-apps running inside an isolated opaque-origin sandbox.",
      "j.s4.label": "04 / 06 · Apps Hub & Sandbox",
      "j.s5.title": "Five Atmospheric Themes & Full Control.",
      "j.s5.desc":
        "Switch effortlessly between Dark Forest, Light Forest, Dark Ocean, Cosmos, and Linear Aurora with instant EN/IT parity and Simple/Advanced settings.",
      "j.s5.label": "05 / 06 · Atmospheric Themes",
      "j.s6.title": "Light Forest & Morning Briefing.",
      "j.s6.desc":
        "Start every morning with a clean daylight palette, spoken local briefing, weather-matched outfit, agenda summary, and zero cloud tracking.",
      "j.s6.label": "06 / 06 · Light Forest & Briefing",
      "shot.smartSetup.label": "Smart Setup · System Readiness",
      "shot.smartSetup.alt": "Omniko Smart Setup Step 2 showing GPU/VRAM, disk space, local LLM, local TTS, and API token readiness checks",
      "shot.mySpace.label": "My Space · Personal Command Cockpit",
      "shot.mySpace.alt": "Omniko My Space Personal Command Cockpit with Today's Plan, Wear Today outfit, Energy SVG rings, and 7-Day Rhythm chart",
      "shot.omnikoRelay.label": "Omniko Relay · Fixed HTTPS URL",
      "shot.omnikoRelay.alt": "Omniko Remote & LAN settings showing Omniko Relay fixed HTTPS URL without VPN",
      "shot.appsHub.label": "Apps Hub · Sandboxed App Factory",
      "shot.appsHub.alt": "Omniko Apps Hub showing Wardrobe, Journal, Calendar, Health, Pantry, CAD/PCB, Workout Pro, and MCP Apps",
      "shot.darkThemes.label": "Dark Forest · Atmospheric Themes",
      "shot.darkThemes.alt": "Omniko Appearance settings with Dark Forest, Light Forest, Dark Ocean, Cosmos, and Linear Aurora themes",

      "showcase.eyebrow": "Real Interface · Clean Install",
      "showcase.title": "Crafted for focus. Light or dark.",
      "showcase.subtitle":
        "Every screenshot below is captured directly from a clean Omniko installation with sample data, no mockups, and no personal information.",
      "showcase.zoom": "Inspect",

      "shot.darkOcean.tab": "Dark Ocean",
      "shot.darkOcean.mini": "Atmospheric dark home",
      "shot.darkOcean.label": "Dark Ocean · Home Workspace",
      "shot.darkOcean.desc":
        "Atmospheric deep-blue workspace with quick-action agent prompts, instant context indicator, and calm typography designed for long local sessions.",
      "shot.darkOcean.alt":
        "Omniko workspace in Dark Ocean theme showing clean chat home and local model selector",

      "shot.lightForest.tab": "Light Forest",
      "shot.lightForest.mini": "Editorial daylight palette",
      "shot.lightForest.label": "Light Forest · Home Workspace",
      "shot.lightForest.desc":
        "Warm paper-white and pine-green daylight theme with the same quiet layout, forest horizon illustration, and full keyboard-first navigation.",
      "shot.lightForest.alt": "Omniko workspace in Light Forest daylight theme",

      "shot.providers.tab": "API & Providers",
      "shot.providers.card": "Dark Forest · API & Providers",
      "shot.providers.mini": "Auto-discovery & VRAM control",
      "shot.providers.label": "Dark Forest · API & Providers",
      "shot.providers.desc":
        "Scan Strata, Ollama, LM Studio, vLLM, and local GGUF engines with one click. Unload all VRAM instantly or keep GPU idle until you send a message.",
      "shot.providers.alt":
        "Omniko Dark Forest settings screen for API and Providers with engine auto-discovery",

      "shot.plugins.tab": "Plugins & Skills",
      "shot.plugins.mini": "SKILL.md, rules & hooks",
      "shot.plugins.label": "Dark Forest · Plugins & Skills",
      "shot.plugins.desc":
        "Modular plugin bundles with progressive SKILL.md loading (zero context bloat), hierarchical AGENTS.md rules, and pre/post-tool safety hooks.",
      "shot.plugins.alt":
        "Omniko Plugins and Skills manager with starter local plugin catalog",

      "shot.agents.tab": "Agents Studio",
      "shot.agents.mini": "Isolated domain assistants",
      "shot.agents.label": "Agents Studio · Domain Isolation",
      "shot.agents.desc":
        "Manage dedicated @health, @coach, @home, and @mail assistants with local-only badges, isolated memory stores, custom voices, and scheduled tasks.",
      "shot.agents.alt":
        "Omniko Agents Studio showing domain-isolated local assistants",

      "shot.onboarding.tab": "Onboarding",
      "shot.onboarding.mini": "6-step guided setup",
      "shot.onboarding.label": "Quick Start · 6-Step Onboarding",
      "shot.onboarding.desc":
        "Clear first-run setup covering local privacy locks, engines, agents, projects, built-in apps, and offline licensing, with no mandatory account.",
      "shot.onboarding.alt": "Omniko 6-step first-run onboarding guide modal",

      "features.eyebrow": "Three Pillars",
      "features.title": "Built around how you actually live.",
      "features.subtitle":
        "Everything you need to use local models in daily life, unified in one calm workspace instead of five separate tools.",
      "feat.multimodal.title": "All Modalities, Any Engine",
      "feat.multimodal.desc":
        "Chat, real-time voice, audio, vision, video, and local files inside one interface. Plug in whatever local engine fits your GPU, and switch freely without losing your history or apps.",
      "feat.apps.title": "Real Apps + App Factory",
      "feat.apps.desc":
        "Start immediately with visual local tools instead of an empty chat. Need something custom? Ask in chat and App Factory builds and launches a self-contained mini-app with persistent local state.",
      "feat.isolation.title": "Strict Isolation & Everywhere Access",
      "feat.isolation.desc":
        "Your health data stays separate from work, mail, and code, enforced locally. Install on Windows in minutes and reach your PC privately from Android via Tailscale, or run fully offline.",

      "core.eyebrow": "Open-Core Model",
      "core.title": "Transparent foundations. Optional power.",
      "core.subtitle":
        "Inspect, self-host, and fork the AGPL-3.0 core freely. Unlock specialized Pro modules when you need them.",
      "core.left.title": "Open-Source Core",
      "core.left.sub": "Free forever for personal local self-hosting, research, and open-source forks.",
      "core.left.i1": "Local chat with SSE streaming & model presets",
      "core.left.i2": "Engine-agnostic providers (llama.cpp, Strata, Ollama, LM Studio, vLLM)",
      "core.left.i3": "OpenAI-compatible gateway (/v1/chat/completions)",
      "core.left.i4": "Voice (STT/TTS), streaming PDF uploads & local backups",
      "core.left.i5": "Privacy Lock (local_only), Docker & Android companion",
      "core.left.link": "Read AGPL-3.0 License →",

      "core.right.badge": "Commercial License",
      "core.right.title": "Omniko Pro",
      "core.right.sub": "Optional closed modules for power users, local teams, and commercial setups.",
      "core.right.i1": "Domain-isolated agents, scheduler & semantic Memory v2 / RAG",
      "core.right.i2": "App Factory & built-in Personal OS apps (Health, Workout Pro, Pantry)",
      "core.right.i3": "3D CAD, KiCad PCB, Fusion 360 MCP & CalculiX FEA studio",
      "core.right.i4": "Media Studio (image/video/3D pipelines) & Live Voice",
      "core.right.i5": "Email, Google, Health, MCP integrations, PC control & Mesh relay",
      "core.right.link": "Read Commercial License →",
      "core.honesty":
        "Transparency note: local_only is an application-level backend lock, not an OS firewall. Manual model downloads and update checks still use the network when triggered.",

      "beta.eyebrow": "Zero Telemetry · Offline Cryptography",
      "beta.title": "Pro Beta Access",
      "beta.subtitle":
        "Pro features unlock with a signed OMNI1.* token verified completely offline using an embedded Ed25519 public key. No account creation, no license server, and no phone-home checks, ever.",
      "beta.badgeSub": "100% Offline Verify",
      "beta.s1.title": "Install the Beta",
      "beta.s1.desc":
        "Download Windows (.exe) or Android (.apk) from GitHub Releases and complete the 6-step onboarding.",
      "beta.s2.title": "Get Your Instant Beta Key",
      "beta.s2.desc":
        "Enter your email below to receive a free 180-day signed OMNI1.* key generated automatically on Cloudflare Workers with zero tracking.",
      "beta.ctaInstant": "Get Free Beta Key",
      "beta.sending": "Generating key...",
      "beta.sentOk": "Done! Check your inbox for your signed OMNI1.* key.",
      "beta.sentInline": "Your 180-day Beta key (copy and paste in Settings → License): ",
      "beta.errEmail": "Please enter a valid email address.",
      "beta.errNet": "Could not reach licenses.omniko.space. Please try again in a moment.",
      "faq.eyebrow": "Frequently Asked Questions",
      "faq.title": "Clear answers, zero hype.",
      "faq.q1": "What is Omniko?",
      "faq.a1": "Omniko is a 100% local personal assistant workspace for Windows, Linux, and Android. Instead of locking you to a single cloud model, it unifies your local models (llama.cpp, Strata, Ollama, LM Studio, vLLM) with live voice, vision, built-in apps, and isolated agents.",
      "faq.q2": "Does Omniko send my chats or health data to the cloud?",
      "faq.a2": "No. Chats, memories, files, and health metrics stay in local SQLite on your machine. Sensitive domains like @health use a local-only privacy lock, and Pro license verification runs completely offline with Ed25519 cryptography.",
      "faq.q3": "How is Omniko different from Open WebUI or LM Studio?",
      "faq.a3": "LM Studio and Ollama run the models, while typical chat UIs leave you an empty prompt box. Omniko connects to those engines and gives you a complete personal workspace with built-in apps (Health, Workout Pro, Pantry, CAD & PCB), App Factory, live voice, local teams, and an Android companion.",
      "faq.q4": "Is Omniko free to use?",
      "faq.a4": "Yes. Omniko Open-Source Core is free forever under GNU AGPL-3.0. During the v3.0 Community Beta, you can also request a free 180-day offline Pro key directly above.",
      "beta.s3.title": "Activate Offline",
      "beta.s3.desc":
        "Paste your signed OMNI1.* key under Settings → License / Account. Verification runs locally in milliseconds with zero network traffic.",
      "beta.envLabel": "Or activate headless via environment variable",
      "beta.copy": "Copy",
      "beta.copied": "Copied",
      "beta.ctaRequest": "Request Pro Beta Key",
      "beta.ctaMaintainer": "Maintainer (@todda98)",

      "closing.title": "Your models. Your apps. Your rules.",
      "closing.sub": "Free to download, fast to launch, 100% yours on PC and Android.",

      "footer.tagline":
        "Your 100% local personal assistant for Windows, Linux, web, and Android, powered by the models you choose.",
      "footer.seal": "Zero external trackers · Zero analytics · Zero third-party CDNs",
      "footer.colProject": "Project",
      "footer.releases": "Latest Release",
      "footer.issues": "Issues & Beta",
      "footer.colDocs": "Docs & Legal",
      "footer.privacyPolicy": "Privacy Policy",
      "footer.privacyDoc": "Privacy Model",
      "footer.security": "Security",
      "footer.commercial": "Commercial License (Pro)",
      "footer.disclaimer":
        "Omniko Open-Source Core is licensed under GNU AGPL-3.0. Optional Omniko Pro modules require a separate commercial license or signed offline beta key. This site (omniko.space) loads zero external scripts, fonts, or cookies.",
    },

    it: {
      "meta.title": "Omniko, Il Tuo Assistente Personale",
      "meta.description":
        "Omniko è il tuo assistente personale 100% locale per Windows, Linux e Android. Unisce llama.cpp, Strata, Ollama, LM Studio o vLLM con voce, visione, app integrate e zero telemetria.",
      "a11y.skip": "Vai al contenuto",

      "nav.home": "Home",
      "nav.idea": "L'Idea",
      "nav.journey": "Tour",
      "nav.showcase": "Showcase",
      "nav.features": "Pilastri",
      "nav.core": "Core vs Pro",
      "nav.beta": "Pro Beta",
      "nav.download": "Download",
      "nav.backToTop": "Torna su",
      "nav.github": "Repository GitHub",

      "hero.badge": "v3.2 · omniko.space · 100% Locale · Zero telemetria",
      "hero.title": "Omniko.<br>Il Tuo Assistente Personale.",
      "hero.subtitle":
        "Omniko non è l'ennesimo modello cloud, è l'assistente locale che mette insieme tutti i tuoi modelli. Unisci testo, voce dal vivo, foto, video, app integrate e memoria isolata sul tuo PC e Android, senza terminale.",
      "hero.meta1": "Licenze offline Ed25519",
      "hero.meta2": "Release verificate SHA-256",
      "hero.meta3": "Pronto per Linux (x64) e Docker",
      "hero.windowLabel": "Omniko · 127.0.0.1 · Locale e Privato",
      "hero.windowStatus": "Pronto Offline",
      "hero.scrollCue": "Perché esiste Omniko",

      "idea.eyebrow": "L'Idea di Fondo",
      "idea.title": "Non un modello. La casa per tutti i tuoi modelli locali.",
      "idea.subtitle":
        "Usare modelli locali non dovrebbe significare destreggiarsi tra cinque tool diversi o una chat vuota. Omniko collega i motori che scegli in un unico assistente personale costruito sulla tua vita.",
      "idea.c1.tag": "Assistenti Cloud",
      "idea.c1.title": "Comodi, ma non sono tuoi.",
      "idea.c1.desc":
        "Memoria, voce e app sono comode, finché salute, abitudini, documenti e vita personale non finiscono sui server di qualcun altro.",
      "idea.c2.tag": "Chat Locali Classiche",
      "idea.c2.title": "Private, ma pur sempre gusci vuoti.",
      "idea.c2.desc":
        "Ottime per parlare con un singolo modello, ma riparti sempre da zero: niente salute, niente app integrate, niente voce dal vivo e ore di terminale.",
      "idea.c3.tag": "Omniko",
      "idea.c3.title": "Tutti i tuoi modelli locali, un solo assistente personale.",
      "idea.c3.desc":
        "Unisci testo, voce live, audio, foto, video, agenti isolati e app pronte, alimentati dai motori locali che scegli tu, interamente sul tuo hardware.",

      "cta.windows": "Scarica per Windows (.exe)",
      "cta.windowsMeta": "x64 standalone · Aggiornamenti atomici",
      "cta.android": "Scarica Android (.apk)",
      "cta.androidMeta": "Release firmata R8 · LiteRT-LM & Relay",
      "cta.storeNote": "<strong>Microsoft Store (MSIX firmato da Microsoft, zero SmartScreen) in arrivo.</strong> Sull'installer diretto <code>.exe</code>, se appare SmartScreen clicca <em>Ulteriori informazioni → Esegui comunque</em>.",

      "journey.eyebrow": "System Walkthrough · 01 / 06",
      "journey.title": "Dentro Omniko v3.2.",
      "journey.subtitle":
        "Esplora schermate reali da un'installazione locale pulita v3.2. Clicca una tappa, muovi il cursore sull'anteprima o aprila a schermo intero.",
      "journey.auto": "Auto",
      "journey.hint": "Clicca una tappa, usa le frecce da tastiera o clicca lo schermo per ingrandire",
      "j.s1.title": "Smart Setup & Diagnostica di Sistema.",
      "j.s1.desc":
        "Scegli testo, voce, immagini o tutto insieme: Omniko verifica in automatico GPU/VRAM, disco libero, LLM locale, voce offline e token API.",
      "j.s1.label": "01 / 06 · Smart Setup & Diagnostica",
      "j.s2.title": "Spazio Personale — Personal Command Cockpit.",
      "j.s2.desc":
        "La tua plancia giornaliera: Morning Briefing vocale, Piano di Oggi + Outfit 1-click, Checklist 72h, anelli Energia e grafico Ritmo 7 Giorni.",
      "j.s2.label": "02 / 06 · Spazio Personale Cockpit",
      "j.s3.title": "Omniko Relay — URL HTTPS Fisso (Zero VPN).",
      "j.s3.desc":
        "Raggiungi il tuo PC da ovunque su https://relay.omniko.space/r/<id> con QR 1-click, revoca istantanea, zero salvataggio prompt e blocco automatico con Privacy Lock.",
      "j.s3.label": "03 / 06 · Omniko Relay Live",
      "j.s4.title": "App Integrate & App Factory in Sandbox.",
      "j.s4.desc":
        "Guardaroba, Diario, Calendario, Salute, Dispensa, Workout Pro e CAD/PCB — più mini-app personalizzate isolate in sandbox a origine opaca.",
      "j.s4.label": "04 / 06 · Hub App & Sandbox",
      "j.s5.title": "Cinque Temi Atmosferici & Controllo Totale.",
      "j.s5.desc":
        "Passa istantaneamente tra Dark Forest, Light Forest, Dark Ocean, Cosmos e Linear Aurora con piena parità EN/IT e impostazioni Simple/Advanced.",
      "j.s5.label": "05 / 06 · Temi Atmosferici",
      "j.s6.title": "Light Forest & Morning Briefing.",
      "j.s6.desc":
        "Inizia la giornata con una palette diurna pulita, briefing vocale locale, outfit abbinato al meteo, agenda e zero tracciamento cloud.",
      "j.s6.label": "06 / 06 · Light Forest & Briefing",
      "shot.smartSetup.label": "Smart Setup · Diagnostica di Sistema",
      "shot.smartSetup.alt": "Smart Setup Omniko Passo 2 con verifiche di sistema per GPU/VRAM, disco, LLM locale, voce offline e token API",
      "shot.mySpace.label": "Spazio Personale · Personal Command Cockpit",
      "shot.mySpace.alt": "Spazio Personale di Omniko con Piano di Oggi, Indossa Oggi, anelli Energia SVG e grafico Ritmo 7 Giorni",
      "shot.omnikoRelay.label": "Omniko Relay · URL HTTPS Fisso",
      "shot.omnikoRelay.alt": "Impostazioni Remote & LAN di Omniko con Omniko Relay URL fisso HTTPS senza VPN",
      "shot.appsHub.label": "Hub App · App Factory in Sandbox",
      "shot.appsHub.alt": "Hub App di Omniko con Guardaroba, Diario, Calendario, Salute, Dispensa, CAD/PCB, Workout Pro e MCP Apps",
      "shot.darkThemes.label": "Dark Forest · Temi Atmosferici",
      "shot.darkThemes.alt": "Impostazioni Aspetto di Omniko con temi Dark Forest, Light Forest, Dark Ocean, Cosmos e Linear Aurora",

      "showcase.eyebrow": "Interfaccia Reale · Installazione Pulita",
      "showcase.title": "Pensato per concentrarsi. Chiaro o scuro.",
      "showcase.subtitle":
        "Ogni screenshot è catturato direttamente da un'installazione pulita di Omniko con dati di esempio, nessun mockup e nessun dato personale.",
      "showcase.zoom": "Ispeziona",

      "shot.darkOcean.tab": "Dark Ocean",
      "shot.darkOcean.mini": "Home scura atmosferica",
      "shot.darkOcean.label": "Dark Ocean · Workspace Home",
      "shot.darkOcean.desc":
        "Tema blu notte atmosferico con prompt rapidi per gli agenti, indicatore di contesto immediato e tipografia rilassante per lunghe sessioni locali.",
      "shot.darkOcean.alt":
        "Workspace Omniko in tema Dark Ocean con home chat pulita e selettore modello locale",

      "shot.lightForest.tab": "Light Forest",
      "shot.lightForest.mini": "Palette chiara editoriale",
      "shot.lightForest.label": "Light Forest · Workspace Home",
      "shot.lightForest.desc":
        "Tema chiaro bianco caldo e verde pino con lo stesso layout essenziale, illustrazione foresta all'orizzonte e navigazione rapida da tastiera.",
      "shot.lightForest.alt": "Workspace Omniko in tema chiaro Light Forest",

      "shot.providers.tab": "API & Provider",
      "shot.providers.card": "Dark Forest · API & Provider",
      "shot.providers.mini": "Auto-discovery e controllo VRAM",
      "shot.providers.label": "Dark Forest · API & Provider",
      "shot.providers.desc":
        "Rileva automaticamente Strata, Ollama, LM Studio, vLLM e motori GGUF locali con un clic. Libera subito tutta la VRAM o lascia la GPU a riposo finché non serve.",
      "shot.providers.alt":
        "Schermata impostazioni API e Provider di Omniko in tema Dark Forest con auto-discovery",

      "shot.plugins.tab": "Plugin & Skill",
      "shot.plugins.mini": "SKILL.md, regole e hook",
      "shot.plugins.label": "Dark Forest · Plugin & Skill",
      "shot.plugins.desc":
        "Pacchetti plugin modulari con caricamento progressivo di SKILL.md (zero spreco di contesto), regole gerarchiche AGENTS.md e hook di sicurezza pre/post-tool.",
      "shot.plugins.alt":
        "Gestore Plugin e Skill di Omniko con catalogo locale iniziale",

      "shot.agents.tab": "Agents Studio",
      "shot.agents.mini": "Assistenti di dominio isolati",
      "shot.agents.label": "Agents Studio · Isolamento Dominio",
      "shot.agents.desc":
        "Gestisci assistenti dedicati @salute, @coach, @casa e @mail con badge solo-locale, memorie isolate, voci personalizzate e task schedulati.",
      "shot.agents.alt":
        "Agents Studio di Omniko con assistenti locali isolati per dominio",

      "shot.onboarding.tab": "Onboarding",
      "shot.onboarding.mini": "Guida rapida in 6 passaggi",
      "shot.onboarding.label": "Quick Start · Onboarding a 6 passaggi",
      "shot.onboarding.desc":
        "Configurazione iniziale chiara per blocchi privacy, motori, agenti, progetti, app integrate e licenza offline, senza alcun account obbligatorio.",
      "shot.onboarding.alt":
        "Modale di onboarding guidato a 6 passaggi di Omniko",

      "features.eyebrow": "Tre Pilastri",
      "features.title": "Costruito su come vivi davvero.",
      "features.subtitle":
        "Tutto quello che serve per usare i modelli locali ogni giorno, riunito in un unico spazio invece di cinque strumenti separati.",
      "feat.multimodal.title": "Tutte le Modalità, Qualsiasi Motore",
      "feat.multimodal.desc":
        "Chat, voce in tempo reale, audio, visione, video e file locali in un'unica interfaccia. Collega il motore adatto alla tua GPU e cambialo liberamente senza perdere cronologia o app.",
      "feat.apps.title": "App Reali + App Factory",
      "feat.apps.desc":
        "Parti subito con strumenti visivi locali invece di una chat vuota. Ti serve qualcosa di tuo? Chiedilo in chat e App Factory crea e apre una mini-app locale con stato persistente.",
      "feat.isolation.title": "Isolamento Totale e Accesso Ovunque",
      "feat.isolation.desc":
        "I dati di salute restano separati da lavoro, email e codice, direttamente sul dispositivo. Installi su Windows in pochi minuti e ti colleghi da Android via Tailscale o offline.",

      "core.eyebrow": "Modello Open-Core",
      "core.title": "Fondamenta trasparenti. Potenza opzionale.",
      "core.subtitle":
        "Ispeziona, ospita in autonomia e fai fork del core AGPL-3.0 liberamente. Attiva i moduli Pro specializzati solo se ti servono.",
      "core.left.title": "Open-Source Core",
      "core.left.sub": "Gratuito per sempre per self-hosting locale personale, ricerca e fork open source.",
      "core.left.i1": "Chat locale con streaming SSE e preset automatici per modello",
      "core.left.i2": "Provider indipendenti dal motore (llama.cpp, Strata, Ollama, LM Studio, vLLM)",
      "core.left.i3": "Gateway compatibile OpenAI (/v1/chat/completions)",
      "core.left.i4": "Voce (STT/TTS), upload PDF in streaming e backup locali",
      "core.left.i5": "Privacy Lock (local_only), Docker e app companion Android",
      "core.left.link": "Leggi la licenza AGPL-3.0 →",

      "core.right.badge": "Licenza Commerciale",
      "core.right.title": "Omniko Pro",
      "core.right.sub": "Moduli chiusi opzionali per power user, team locali e installazioni commerciali.",
      "core.right.i1": "Agenti di dominio isolati, scheduler e Memoria semantica v2 / RAG",
      "core.right.i2": "App Factory e app Personal OS integrate (Health, Workout Pro, Pantry)",
      "core.right.i3": "Studio CAD 3D, PCB KiCad, MCP Fusion 360 e FEA CalculiX",
      "core.right.i4": "Media Studio (pipeline immagini/video/3D) e Live Voice",
      "core.right.i5": "Integrazioni Email, Google, Health, MCP, controllo PC e Mesh relay",
      "core.right.link": "Leggi la Licenza Commerciale →",
      "core.honesty":
        "Nota di trasparenza: local_only è un blocco applicativo lato backend, non un firewall OS. I download manuali dei modelli e il controllo aggiornamenti usano comunque la rete quando attivati.",

      "beta.eyebrow": "Zero Telemetria · Crittografia Offline",
      "beta.title": "Pro Beta Access",
      "beta.subtitle":
        "Le funzioni Pro si sbloccano con un token firmato OMNI1.* verificato completamente offline tramite chiave pubblica Ed25519 integrata. Nessun account, nessun server di licenza, nessun controllo remoto.",
      "beta.badgeSub": "Verifica 100% Offline",
      "beta.s1.title": "Installa la Beta",
      "beta.s1.desc":
        "Scarica Windows (.exe) o Android (.apk) da GitHub Releases e completa la guida iniziale in 6 passaggi.",
      "beta.s2.title": "Ottieni la Chiave Beta Istantanea",
      "beta.s2.desc":
        "Inserisci la tua email qui sotto per ricevere una chiave OMNI1.* gratuita valida 180 giorni, firmata in automatico su Cloudflare Workers senza tracciamento.",
      "beta.ctaInstant": "Ottieni Chiave Beta Gratis",
      "beta.sending": "Generazione chiave...",
      "beta.sentOk": "Fatto! Controlla la tua email per la chiave firmata OMNI1.*.",
      "beta.sentInline": "La tua chiave Beta da 180 giorni (incollala in Impostazioni → Licenza): ",
      "beta.errEmail": "Inserisci un indirizzo email valido.",
      "beta.errNet": "Impossibile contattare licenses.omniko.space. Riprova tra un attimo.",
      "faq.eyebrow": "Domande Frequenti",
      "faq.title": "Risposte chiare, zero hype.",
      "faq.q1": "Cos'è Omniko?",
      "faq.a1": "Omniko è un assistente personale 100% locale per Windows, Linux e Android. Invece di legarti a un singolo modello cloud, unisce i tuoi modelli locali (llama.cpp, Strata, Ollama, LM Studio, vLLM) con voce dal vivo, visione, app integrate e agenti isolati.",
      "faq.q2": "Omniko invia le mie chat o i dati salute al cloud?",
      "faq.a2": "No. Chat, memorie, file e dati di salute restano in SQLite locale sul tuo dispositivo. I domini sensibili come @salute usano il blocco solo-locale e la verifica della licenza Pro gira offline con crittografia Ed25519.",
      "faq.q3": "In cosa si differenzia Omniko da Open WebUI o LM Studio?",
      "faq.a3": "LM Studio e Ollama eseguono i modelli, mentre le chat UI classiche offrono solo una casella di testo vuota. Omniko si collega a quei motori e ti offre un workspace personale completo con app integrate (Health, Workout Pro, Pantry, CAD & PCB), App Factory, voce dal vivo, team locali e app Android.",
      "faq.q4": "Omniko è gratuito?",
      "faq.a4": "Sì. Omniko Open-Source Core è gratuito per sempre con licenza GNU AGPL-3.0. Durante la Community Beta v3.0 puoi anche richiedere subito sopra una chiave Pro offline gratuita valida 180 giorni.",
      "beta.s3.title": "Attiva Offline",
      "beta.s3.desc":
        "Incolla la tua chiave firmata OMNI1.* in Impostazioni → Licenza / Account. La verifica avviene in locale in millisecondi con zero traffico di rete.",
      "beta.envLabel": "Oppure attiva da terminale tramite variabile d'ambiente",
      "beta.copy": "Copia",
      "beta.copied": "Copiato",
      "beta.ctaRequest": "Richiedi Chiave Pro Beta",
      "beta.ctaMaintainer": "Manutentore (@todda98)",

      "closing.title": "I tuoi modelli. Le tue app. Le tue regole.",
      "closing.sub": "Gratuito da scaricare, rapido da avviare, 100% tuo su PC e Android.",

      "footer.tagline":
        "Il tuo assistente personale 100% locale per Windows, Linux, web e Android, alimentato dai modelli che scegli tu.",
      "footer.seal": "Zero tracker esterni · Zero analytics · Zero CDN di terze parti",
      "footer.colProject": "Progetto",
      "footer.releases": "Ultima Release",
      "footer.issues": "Issue & Beta",
      "footer.colDocs": "Documentazione e Licenze",
      "footer.privacyPolicy": "Informativa Privacy",
      "footer.privacyDoc": "Modello Privacy",
      "footer.security": "Sicurezza",
      "footer.commercial": "Licenza Commerciale (Pro)",
      "footer.disclaimer":
        "Omniko Open-Source Core è rilasciato con licenza GNU AGPL-3.0. I moduli opzionali Omniko Pro richiedono una licenza commerciale separata o una chiave beta offline firmata. Questo sito (omniko.space) non carica script, font o cookie esterni.",
    },
  };

  const SHOTS = [
    { id: "smart-setup", src: "assets/smart-setup.webp", w: 2160, h: 1350, tabKey: "j.s1.title", labelKey: "shot.smartSetup.label", descKey: "j.s1.desc", altKey: "shot.smartSetup.alt" },
    { id: "my-space", src: "assets/my-space-cockpit.webp", w: 2160, h: 1350, tabKey: "j.s2.title", labelKey: "shot.mySpace.label", descKey: "j.s2.desc", altKey: "shot.mySpace.alt" },
    { id: "omniko-relay", src: "assets/omniko-relay.webp", w: 2160, h: 1350, tabKey: "j.s3.title", labelKey: "shot.omnikoRelay.label", descKey: "j.s3.desc", altKey: "shot.omnikoRelay.alt" },
    { id: "apps-hub", src: "assets/apps-hub-v32.webp", w: 2160, h: 1350, tabKey: "j.s4.title", labelKey: "shot.appsHub.label", descKey: "j.s4.desc", altKey: "shot.appsHub.alt" },
    { id: "dark-themes", src: "assets/dark-forest-themes.webp", w: 2160, h: 1350, tabKey: "j.s5.title", labelKey: "shot.darkThemes.label", descKey: "j.s5.desc", altKey: "shot.darkThemes.alt" },
    { id: "light-forest", src: "assets/light-forest-v3.webp", w: 2160, h: 1350, tabKey: "j.s6.title", labelKey: "shot.lightForest.label", descKey: "j.s6.desc", altKey: "shot.lightForest.alt" },
  ];

  const JOURNEY_LABELS = ["j.s1.label", "j.s2.label", "j.s3.label", "j.s4.label", "j.s5.label", "j.s6.label"];

  let currentLang = "en";
  let currentShotId = "smart-setup";
  let activeJourneyStep = 0;

  const t = (key) => (I18N[currentLang] && I18N[currentLang][key]) || I18N.en[key] || key;

  /* ---------- Showcase Explorer ---------- */
  const stageImage = document.getElementById("stageImage");
  const stageTitle = document.getElementById("stageTitle");
  const stageDesc = document.getElementById("stageDesc");
  const stageThemeLabel = document.getElementById("stageThemeLabel");
  const showcasePanel = document.getElementById("showcase-panel");
  const tabButtons = Array.from(document.querySelectorAll(".tab-btn"));
  const shotCards = Array.from(document.querySelectorAll(".shot-card"));
  const langButtons = Array.from(document.querySelectorAll(".lang-btn"));

  function renderShowcase(shotId, animate = true) {
    const shot = SHOTS.find((s) => s.id === shotId) || SHOTS[0];
    currentShotId = shot.id;

    tabButtons.forEach((btn) => {
      const active = btn.dataset.shot === shot.id;
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-selected", active ? "true" : "false");
    });

    shotCards.forEach((card) => card.classList.toggle("is-active", card.dataset.shot === shot.id));
    if (showcasePanel) showcasePanel.setAttribute("aria-labelledby", `tab-${shot.id}`);

    const applyUpdate = () => {
      if (stageImage) {
        stageImage.src = shot.src;
        stageImage.width = shot.w;
        stageImage.height = shot.h;
        stageImage.alt = t(shot.altKey);
        stageImage.classList.remove("is-swapping");
      }
      if (stageTitle) stageTitle.textContent = t(shot.tabKey);
      if (stageDesc) stageDesc.textContent = t(shot.descKey);
      if (stageThemeLabel) stageThemeLabel.textContent = t(shot.labelKey);
    };

    if (animate && stageImage && !stageImage.src.endsWith(shot.src)) {
      stageImage.classList.add("is-swapping");
      window.setTimeout(applyUpdate, 120);
    } else {
      applyUpdate();
    }
  }

  /* ---------- Interactive System Walkthrough ---------- */
  const journeySection = document.getElementById("journey");
  const journeyStepCards = Array.from(document.querySelectorAll(".journey-step-card"));
  const journeyScreens = Array.from(document.querySelectorAll(".holo-screen"));
  const journeyPhaseCode = document.getElementById("journeyPhaseCode");
  const journeyPhaseFill = document.getElementById("journeyPhaseFill");
  const journeyPlayBtn = document.getElementById("journeyPlayBtn");
  const journeyPrevBtn = document.getElementById("journeyPrevBtn");
  const journeyNextBtn = document.getElementById("journeyNextBtn");
  const holoStage = document.getElementById("holoStage");
  const holoAura = document.getElementById("holoAura");
  const holoViewport = document.getElementById("holoViewport");
  const holoLabel = document.getElementById("holoLabel");

  const WALKTHROUGH_SHOT_IDS = ["smart-setup", "cosmos-home", "settings-simple", "agents", "team-workspace", "light-forest"];
  let autoPlayEnabled = !REDUCED_MOTION;
  let autoPlayTimer = null;
  let isHoveringStage = false;

  function restartAutoPlayTimer() {
    if (autoPlayTimer) {
      window.clearTimeout(autoPlayTimer);
      autoPlayTimer = null;
    }
    if (!autoPlayEnabled || isHoveringStage || REDUCED_MOTION) return;
    autoPlayTimer = window.setTimeout(() => {
      setJourneyStep((activeJourneyStep + 1) % 6, true);
    }, 5500);
  }

  function setJourneyStep(stepIdx, triggerScan = true) {
    const idx = ((stepIdx % 6) + 6) % 6;
    const changed = idx !== activeJourneyStep;
    activeJourneyStep = idx;
    currentShotId = WALKTHROUGH_SHOT_IDS[idx] || "onboarding";

    journeyStepCards.forEach((card, i) => {
      const active = i === idx;
      card.classList.toggle("is-active", active);
      card.setAttribute("aria-selected", active ? "true" : "false");
      card.classList.remove("is-auto");
      if (active && autoPlayEnabled && !isHoveringStage && !REDUCED_MOTION) {
        void card.offsetWidth;
        card.classList.add("is-auto");
      }
    });

    journeyScreens.forEach((el, i) => {
      el.classList.toggle("is-active", i === idx);
      el.classList.toggle("is-prev", i < idx);
    });

    if (journeyPhaseCode) {
      journeyPhaseCode.textContent = `STEP 0${idx + 1} / 06`;
    }
    if (journeyPhaseFill) {
      journeyPhaseFill.style.width = `${((idx + 1) / 6) * 100}%`;
    }
    if (holoLabel) {
      holoLabel.textContent = t(JOURNEY_LABELS[idx]);
    }
    if (holoAura) {
      holoAura.setAttribute("data-active-step", String(idx));
    }
    if (journeyPlayBtn) {
      journeyPlayBtn.classList.toggle("is-playing", autoPlayEnabled);
      journeyPlayBtn.setAttribute("aria-pressed", autoPlayEnabled ? "true" : "false");
    }

    if (changed && triggerScan && holoStage && !REDUCED_MOTION) {
      holoStage.classList.remove("is-transitioning");
      void holoStage.offsetWidth;
      holoStage.classList.add("is-transitioning");
    }

    restartAutoPlayTimer();
  }

  function updateJourneyPinning() {
    // Walkthrough is now interactive without scroll-hijacking
  }

  journeyStepCards.forEach((card) => {
    card.addEventListener("click", () => {
      const idx = Number(card.dataset.step || 0);
      setJourneyStep(idx, true);
    });
  });

  journeyPrevBtn?.addEventListener("click", (e) => {
    e.stopPropagation();
    setJourneyStep(activeJourneyStep - 1, true);
  });

  journeyNextBtn?.addEventListener("click", (e) => {
    e.stopPropagation();
    setJourneyStep(activeJourneyStep + 1, true);
  });

  journeyPlayBtn?.addEventListener("click", () => {
    autoPlayEnabled = !autoPlayEnabled;
    setJourneyStep(activeJourneyStep, false);
  });

  journeySection?.addEventListener("keydown", (e) => {
    if (e.key === "ArrowRight" || e.key === "ArrowDown") {
      e.preventDefault();
      setJourneyStep(activeJourneyStep + 1, true);
    } else if (e.key === "ArrowLeft" || e.key === "ArrowUp") {
      e.preventDefault();
      setJourneyStep(activeJourneyStep - 1, true);
    }
  });

  // Dynamic 3D mouse tilt + specular glass glare on walkthrough stage
  if (holoStage && !REDUCED_MOTION) {
    holoStage.addEventListener("mouseenter", () => {
      isHoveringStage = true;
      if (autoPlayTimer) {
        window.clearTimeout(autoPlayTimer);
        autoPlayTimer = null;
      }
      journeyStepCards.forEach((c) => c.classList.remove("is-auto"));
    });

    holoStage.addEventListener("mousemove", (e) => {
      const rect = holoStage.getBoundingClientRect();
      const px = (e.clientX - rect.left) / rect.width;
      const py = (e.clientY - rect.top) / rect.height;
      const tiltY = (px - 0.5) * 6.5;
      const tiltX = (0.5 - py) * 5.0;
      holoStage.style.setProperty("--tilt-x", `${tiltX.toFixed(2)}deg`);
      holoStage.style.setProperty("--tilt-y", `${tiltY.toFixed(2)}deg`);
      holoStage.style.setProperty("--glare-x", `${(px * 100).toFixed(1)}%`);
      holoStage.style.setProperty("--glare-y", `${(py * 100).toFixed(1)}%`);
    });

    holoStage.addEventListener("mouseleave", () => {
      isHoveringStage = false;
      holoStage.style.setProperty("--tilt-x", "0deg");
      holoStage.style.setProperty("--tilt-y", "0deg");
      setJourneyStep(activeJourneyStep, false);
    });
  }

  holoViewport?.addEventListener("click", () => {
    const btn = document.getElementById("openLightbox");
    btn?.click();
  });
  holoViewport?.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      document.getElementById("openLightbox")?.click();
    }
  });

  /* ---------- Language Switching ---------- */
  function applyLanguage(lang) {
    currentLang = lang === "it" ? "it" : "en";
    document.documentElement.lang = currentLang;
    document.title = t("meta.title");

    const descMeta = document.querySelector('meta[name="description"]');
    if (descMeta) descMeta.setAttribute("content", t("meta.description"));

    langButtons.forEach((btn) => {
      const active = btn.dataset.lang === currentLang;
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });

    const tokenKeys = new Set([
      "feat.privacy.desc",
      "feat.updates.desc",
      "core.left.i3",
      "core.left.i5",
      "core.right.sub",
      "core.honesty",
      "beta.subtitle",
      "beta.s1.desc",
      "beta.s2.desc",
      "beta.s3.desc",
      "j.s4.desc",
      "j.s5.desc",
    ]);

    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const key = el.dataset.i18n;
      const val = t(key);
      if (tokenKeys.has(key)) {
        const frag = document.createDocumentFragment();
        const tokens = val.split(/(local_only|\/api\/download-apk|SHA256SUMS|\/v1\/chat\/completions|omnilocal_pro\/|OMNI1\.\*|Ed25519|@todda98|@health|@salute|@coach|@home|@casa|@mail|SKILL\.md|AGENTS\.md|\.exe|\.apk)/g);
        tokens.forEach((tok) => {
          if (!tok) return;
          if (/^(local_only|\/api\/download-apk|SHA256SUMS|\/v1\/chat\/completions|omnilocal_pro\/|OMNI1\.\*|@todda98|@health|@salute|@coach|@home|@casa|@mail|SKILL\.md|AGENTS\.md|\.exe|\.apk)$/.test(tok)) {
            const c = document.createElement("code");
            c.textContent = tok;
            frag.appendChild(c);
          } else if (tok === "Ed25519") {
            const s = document.createElement("strong");
            s.textContent = tok;
            frag.appendChild(s);
          } else {
            frag.appendChild(document.createTextNode(tok));
          }
        });
        el.replaceChildren(frag);
      } else {
        el.textContent = val;
      }
    });

    document.querySelectorAll("[data-i18n-html]").forEach((el) => {
      if (el.dataset.i18nHtml === "hero.title") {
        const parts = t("hero.title").split("<br>");
        const frag = document.createDocumentFragment();
        parts.forEach((part, idx) => {
          if (idx > 0) frag.appendChild(document.createElement("br"));
          frag.appendChild(document.createTextNode(part));
        });
        el.replaceChildren(frag);
      }
    });

    document.querySelectorAll("[data-i18n-alt]").forEach((el) => {
      el.setAttribute("alt", t(el.dataset.i18nAlt));
    });

    document.querySelectorAll("[data-i18n-title]").forEach((el) => {
      const label = t(el.dataset.i18nTitle);
      el.setAttribute("title", label);
      el.setAttribute("aria-label", label);
    });

    renderShowcase(currentShotId, false);
    setJourneyStep(activeJourneyStep, false);

    try {
      window.localStorage.setItem("omnilocal_site_lang", currentLang);
    } catch (_) {
      // Ignore storage access restrictions
    }
  }

  langButtons.forEach((btn) => btn.addEventListener("click", () => applyLanguage(btn.dataset.lang)));

  /* ---------- Showcase Controls + Lightbox ---------- */
  tabButtons.forEach((btn, idx) => {
    btn.addEventListener("click", () => renderShowcase(btn.dataset.shot, true));
    btn.addEventListener("keydown", (e) => {
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
        e.preventDefault();
        const dir = e.key === "ArrowRight" ? 1 : -1;
        const next = tabButtons[(idx + dir + tabButtons.length) % tabButtons.length];
        next.focus();
        renderShowcase(next.dataset.shot, true);
      }
    });
  });

  shotCards.forEach((card) => {
    card.addEventListener("click", () => {
      renderShowcase(card.dataset.shot, true);
      const showcaseEl = document.getElementById("showcase");
      if (showcaseEl && window.scrollY > showcaseEl.offsetTop + 320) {
        showcaseEl.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    });
  });

  const lightbox = document.getElementById("lightbox");
  const lightboxImg = document.getElementById("lightboxImg");
  const lightboxCaption = document.getElementById("lightboxCaption");

  function openModal() {
    if (!lightbox || typeof lightbox.showModal !== "function") return;
    const shot = SHOTS.find((s) => s.id === currentShotId) || SHOTS[0];
    if (lightboxImg) {
      lightboxImg.src = shot.src;
      lightboxImg.alt = t(shot.altKey);
    }
    if (lightboxCaption) lightboxCaption.textContent = t(shot.labelKey);
    lightbox.showModal();
  }

  document.getElementById("openLightbox")?.addEventListener("click", openModal);
  document.getElementById("stageImageBtn")?.addEventListener("click", openModal);
  document.getElementById("closeLightbox")?.addEventListener("click", () => lightbox?.close());
  lightbox?.addEventListener("click", (e) => {
    if (e.target === lightbox) lightbox.close();
  });

  /* ---------- Copy Env Snippet ---------- */
  const copyBtn = document.getElementById("copyEnvBtn");
  const envCode = document.getElementById("envCode");
  copyBtn?.addEventListener("click", async () => {
    const text = envCode ? envCode.textContent.trim() : "";
    try {
      await navigator.clipboard.writeText(text);
      copyBtn.textContent = t("beta.copied");
      window.setTimeout(() => { copyBtn.textContent = t("beta.copy"); }, 1800);
    } catch (_) {
      copyBtn.textContent = t("beta.copy");
    }
  });

  /* ---------- Self-Serve Community Beta Key Form ---------- */
  const betaForm = document.getElementById("betaKeyForm");
  const betaEmailInput = document.getElementById("betaEmailInput");
  const betaSubmitBtn = document.getElementById("betaSubmitBtn");
  const betaFormStatus = document.getElementById("betaFormStatus");
  betaForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const email = (betaEmailInput?.value || "").trim();
    if (!email || !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email)) {
      if (betaFormStatus) {
        betaFormStatus.classList.add("is-error");
        betaFormStatus.textContent = t("beta.errEmail");
      }
      return;
    }
    if (betaSubmitBtn) betaSubmitBtn.disabled = true;
    if (betaFormStatus) {
      betaFormStatus.classList.remove("is-error");
      betaFormStatus.textContent = t("beta.sending");
    }
    try {
      const res = await fetch("https://licenses.omniko.space/api/beta-key", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data?.error || "Request failed");
      }
      if (betaFormStatus) {
        betaFormStatus.classList.remove("is-error");
        if (data.already_issued) {
          betaFormStatus.textContent = data.message || t("beta.sentOk");
        } else if (data.emailed) {
          betaFormStatus.textContent = t("beta.sentOk");
        } else if (data.license_key) {
          betaFormStatus.textContent = `${t("beta.sentInline")}${data.license_key}`;
        } else {
          betaFormStatus.textContent = t("beta.sentOk");
        }
      }
    } catch (_) {
      if (betaFormStatus) {
        betaFormStatus.classList.add("is-error");
        betaFormStatus.textContent = t("beta.errNet");
      }
    } finally {
      if (betaSubmitBtn) betaSubmitBtn.disabled = false;
    }
  });

  /* ---------- Mobile Menu ---------- */
  const menuToggle = document.getElementById("menuToggle");
  const mobileNav = document.getElementById("mobileNav");
  menuToggle?.addEventListener("click", () => {
    const expanded = menuToggle.getAttribute("aria-expanded") === "true";
    menuToggle.setAttribute("aria-expanded", expanded ? "false" : "true");
    if (mobileNav) mobileNav.hidden = expanded;
  });
  mobileNav?.querySelectorAll("a").forEach((link) => {
    link.addEventListener("click", () => {
      menuToggle?.setAttribute("aria-expanded", "false");
      mobileNav.hidden = true;
    });
  });

  /* ---------- Scroll Choreography (Progress, Header, 3D Hero Tilt, Pinned Journey, HUD Rail) ---------- */
  const siteHeader = document.getElementById("siteHeader");
  const progressBar = document.getElementById("scrollProgressBar");
  const heroWindow = document.getElementById("heroWindow");
  const backToTopBtn = document.getElementById("backToTop");
  const navLinks = Array.from(document.querySelectorAll(".site-nav a[data-nav]"));
  const hudNodes = Array.from(document.querySelectorAll(".hud-node"));
  const trackedSections = hudNodes.map((n) => document.getElementById(n.dataset.section)).filter(Boolean);

  // Point navbar direct Download CTA to Android APK automatically on Android devices
  if (/android/i.test(navigator.userAgent || "")) {
    const navDl = document.getElementById("navDownloadBtn");
    const mobDl = document.getElementById("mobileDownloadBtn");
    if (navDl) navDl.setAttribute("href", "/download/android");
    if (mobDl) mobDl.setAttribute("href", "/download/android");
  }

  let ticking = false;
  function onScrollFrame() {
    ticking = false;
    const y = window.scrollY || window.pageYOffset || 0;
    const maxScroll = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);

    if (progressBar) {
      progressBar.style.width = `${Math.min(100, Math.max(0, (y / maxScroll) * 100))}%`;
    }

    if (siteHeader) {
      siteHeader.classList.toggle("is-scrolled", y > 24);
    }

    if (backToTopBtn) {
      backToTopBtn.classList.toggle("is-visible", y > 420);
    }

    // 3D hero perspective flattening on scroll
    if (heroWindow && !REDUCED_MOTION && window.innerWidth > 760) {
      const p = Math.min(1, Math.max(0, y / 520));
      const rx = (1 - p) * 9;
      const sc = 0.965 + p * 0.035;
      heroWindow.style.setProperty("--hero-rx", `${rx.toFixed(2)}deg`);
      heroWindow.style.setProperty("--hero-sc", `${sc.toFixed(4)}`);
    }

    // Pinned scroll journey progression
    if (journeySection && journeySection.classList.contains("is-pinned")) {
      const rect = journeySection.getBoundingClientRect();
      const total = Math.max(1, rect.height - window.innerHeight + 68);
      const progressed = Math.min(1, Math.max(0, (68 - rect.top) / total));
      const stepIdx = Math.min(5, Math.floor(progressed * 6));
      if (stepIdx !== activeJourneyStep) {
        setJourneyStep(stepIdx, true);
      }
    }

    // Active section indicator on right HUD rail and top navbar
    if (hudNodes.length && trackedSections.length) {
      const probeY = y + window.innerHeight * 0.35;
      let currentId = trackedSections[0].id;
      for (const sec of trackedSections) {
        if (sec.offsetTop <= probeY) currentId = sec.id;
      }
      hudNodes.forEach((node) => {
        node.classList.toggle("is-active", node.dataset.section === currentId);
      });
      navLinks.forEach((link) => {
        link.classList.toggle("is-active", link.dataset.nav === currentId);
      });
    }
  }

  function scheduleScroll() {
    if (!ticking) {
      ticking = true;
      window.requestAnimationFrame(onScrollFrame);
    }
  }

  window.addEventListener("scroll", scheduleScroll, { passive: true });
  window.addEventListener("resize", () => {
    updateJourneyPinning();
    scheduleScroll();
  }, { passive: true });
  onScrollFrame();

  /* ---------- IntersectionObserver Reveal Choreography ---------- */
  const revealEls = Array.from(document.querySelectorAll(".reveal"));
  if ("IntersectionObserver" in window && !REDUCED_MOTION) {
    const io = new IntersectionObserver(
      (entries) => {
        let stagger = 0;
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            const el = entry.target;
            el.style.transitionDelay = `${Math.min(stagger * 55, 220)}ms`;
            el.classList.add("is-visible");
            io.unobserve(el);
            stagger += 1;
          }
        });
      },
      { threshold: 0.08, rootMargin: "0px 0px -36px 0px" }
    );
    revealEls.forEach((el) => io.observe(el));

    // Safety net: ensure already-above-fold or skipped items never remain stuck invisible
    window.setTimeout(() => {
      revealEls.forEach((el) => {
        if (el.getBoundingClientRect().top < window.innerHeight * 1.15) {
          el.classList.add("is-visible");
        }
      });
    }, 900);
  } else {
    revealEls.forEach((el) => el.classList.add("is-visible"));
  }

  /* ---------- Mouse-Tracking Radial Spotlight Cards ---------- */
  if (!REDUCED_MOTION && window.matchMedia("(pointer: fine)").matches) {
    document.querySelectorAll(".spotlight").forEach((card) => {
      card.addEventListener("pointermove", (e) => {
        const rect = card.getBoundingClientRect();
        card.style.setProperty("--mx", `${e.clientX - rect.left}px`);
        card.style.setProperty("--my", `${e.clientY - rect.top}px`);
      }, { passive: true });
    });
  }

  /* ---------- Ambient Neural Constellation Canvas (Zero deps, GPU-light) ---------- */
  const canvas = document.getElementById("neuralCanvas");
  if (canvas && !REDUCED_MOTION) {
    const ctx = canvas.getContext("2d");
    let cw = 0;
    let ch = 0;
    let dpr = 1;
    let nodes = [];
    const pointer = { x: -9999, y: -9999 };
    let rafId = null;

    function initCanvas() {
      dpr = Math.min(window.devicePixelRatio || 1, 1.75);
      cw = window.innerWidth;
      ch = window.innerHeight;
      canvas.width = Math.floor(cw * dpr);
      canvas.height = Math.floor(ch * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      const count = cw < 760 ? 22 : 44;
      nodes = Array.from({ length: count }, (_, i) => ({
        x: Math.random() * cw,
        y: Math.random() * ch,
        vx: (Math.random() - 0.5) * 0.24,
        vy: (Math.random() - 0.5) * 0.22,
        r: Math.random() * 1.4 + 0.9,
        hue: i % 3 === 0 ? "103, 232, 249" : i % 3 === 1 ? "135, 223, 196" : "129, 140, 248",
      }));
    }

    function drawFrame() {
      ctx.clearRect(0, 0, cw, ch);

      const linkDist = cw < 760 ? 115 : 155;
      for (let i = 0; i < nodes.length; i++) {
        const n = nodes[i];
        n.x += n.vx;
        n.y += n.vy;

        if (n.x < -10) n.x = cw + 10;
        if (n.x > cw + 10) n.x = -10;
        if (n.y < -10) n.y = ch + 10;
        if (n.y > ch + 10) n.y = -10;

        // Subtle attraction to pointer
        const dxp = pointer.x - n.x;
        const dyp = pointer.y - n.y;
        const dp = Math.hypot(dxp, dyp);
        if (dp < 190 && dp > 1) {
          n.x += (dxp / dp) * 0.28;
          n.y += (dyp / dp) * 0.28;
          ctx.beginPath();
          ctx.moveTo(n.x, n.y);
          ctx.lineTo(pointer.x, pointer.y);
          ctx.strokeStyle = `rgba(103, 232, 249, ${((1 - dp / 190) * 0.14).toFixed(3)})`;
          ctx.lineWidth = 0.7;
          ctx.stroke();
        }

        // Synaptic links between nearby nodes
        for (let j = i + 1; j < nodes.length; j++) {
          const m = nodes[j];
          const d = Math.hypot(n.x - m.x, n.y - m.y);
          if (d < linkDist) {
            ctx.beginPath();
            ctx.moveTo(n.x, n.y);
            ctx.lineTo(m.x, m.y);
            ctx.strokeStyle = `rgba(135, 223, 196, ${((1 - d / linkDist) * 0.11).toFixed(3)})`;
            ctx.lineWidth = 0.65;
            ctx.stroke();
          }
        }

        ctx.beginPath();
        ctx.arc(n.x, n.y, n.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(${n.hue}, 0.72)`;
        ctx.fill();
      }

      rafId = window.requestAnimationFrame(drawFrame);
    }

    initCanvas();
    drawFrame();

    window.addEventListener("resize", initCanvas, { passive: true });
    window.addEventListener("pointermove", (e) => {
      pointer.x = e.clientX;
      pointer.y = e.clientY;
    }, { passive: true });
    window.addEventListener("pointerleave", () => {
      pointer.x = -9999;
      pointer.y = -9999;
    });

    document.addEventListener("visibilitychange", () => {
      if (document.hidden && rafId) {
        window.cancelAnimationFrame(rafId);
        rafId = null;
      } else if (!document.hidden && !rafId) {
        drawFrame();
      }
    });
  }

  /* ---------- Init ---------- */
  let initialLang = "en";
  try {
    const saved = window.localStorage.getItem("omnilocal_site_lang");
    if (saved === "it" || saved === "en") initialLang = saved;
  } catch (_) {
    initialLang = "en";
  }
  applyLanguage(initialLang);
})();
