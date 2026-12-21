# Licenza e uso

OmniLocal AI è distribuito con **doppia licenza**:

1. **GNU Affero General Public License v3.0 (AGPL-3.0)**: è la licenza
   open source del progetto. Il testo canonico completo è in [`LICENSE`](../LICENSE).
2. **Licenza commerciale**: per incorporare, rebrandizzare, white-label o
   offrire OmniLocal AI (o lavori derivati) come servizio hosted o proprietario
   senza gli obblighi di disclosure dell'AGPL, contatta il manutentore tramite
   GitHub: <https://github.com/todda98/omnilocal-ai> (non usare indirizzi
   email non pubblicati dal manutentore).

La nota di dual licensing è stata spostata dal file `LICENSE` a questo
documento, così che `LICENSE` contenga solo il testo canonico della licenza.
Il copyright del progetto è indicato in [`NOTICE`](../NOTICE).

> **Avvertenza:** questo documento è un riassunto informativo e non costituisce
> consulenza legale. Fanno fede il testo integrale della licenza e gli
> eventuali accordi firmati; per casi specifici rivolgiti a un legale.

## FAQ

### Quale licenza si applica?

La versione 3.0 della GNU Affero General Public License (AGPL-3.0), nella
versione pubblicata dalla Free Software Foundation, come riportato dal file
`LICENSE` e dal README. Il testo attuale non dichiara esplicitamente
"AGPL-3.0-or-later": la scelta tra licenza a versione 3.0 e "o successiva"
non va cambiata senza parere legale. Se hai bisogno di certezze sulla
formulazione da usare in un progetto derivato o in un contratto, chiedi prima
un parere legale.

### Posso usare OmniLocal AI per uso personale o self-hosted?

Sì. Con la AGPL-3.0 puoi usare, studiare, modificare e self-hostare il
progetto. Se modifichi il software e lo metti a disposizione di altri, o lo
offri via rete, valgono gli obblighi spiegati nelle domande seguenti. Per uso
strettamente personale e senza distribuzione non hai obblighi di pubblicazione
del sorgente.

### Posso usarlo in azienda?

Sì: la AGPL-3.0 non vieta l'uso commerciale né l'uso interno. La AGPL-3.0
aggiunge, rispetto alla GPL, un obbligo specifico quando un utente interagisce
con una versione modificata del programma **attraverso una rete**: in quel caso
deve ricevere un'offerta di accesso al sorgente corrispondente (sezione 13
della licenza). Se distribuisci il software o una sua versione modificata,
valgono anche gli obblighi di distribuzione del sorgente e della licenza. Se
l'uso è interno e non configura distribuzione o offerta via rete, gli obblighi
specifici vanno comunque valutati con un legale in base al tuo caso.

### Posso modificare e ridistribuire?

Sì, alle condizioni della AGPL-3.0. In sintesi (non sostitutiva del testo):

- chi riceve il software deve ricevere anche il sorgente corrispondente, o
  un'offerta scritta di ottenerlo, secondo la licenza;
- devi mantenere la licenza AGPL-3.0 e i notice di copyright/licenza;
- se offri un servizio in rete basato su una versione modificata, devi mettere
  a disposizione degli utenti il sorgente della versione modificata;
- non puoi imporre restrizioni ulteriori sull'esercizio dei diritti concessi
  dalla AGPL-3.0;
- eventuali modifiche sono a tua volta coperte dalla AGPL-3.0, salvo diverse
  disposizioni del titolare del copyright.

### Cosa succede se offro OmniLocal come servizio via rete?

Se metti a disposizione via rete una versione modificata, la sezione 13 della
AGPL-3.0 richiede che gli utenti possano accedere al sorgente corrispondente
della versione che stanno usando. L'obbligo riguarda la versione modificata e
il modo in cui gli utenti interagiscono con il programma, non tutti i dati
personali o i contenuti dell'utente. Chi non vuole rispettare questi obblighi
può richiedere la licenza commerciale.

### Plugin e app generate ereditano la licenza?

Non c'è una risposta automatica valida per ogni caso; dipende da cosa contiene
l'opera e da come viene distribuita.

- I template, gli esempi e il codice fornito con OmniLocal AI (per esempio
  l'helper `window.OmniApp`, gli script di App Factory e il codice del
  progetto) fanno parte di OmniLocal AI e sono distribuiti in AGPL-3.0.
- Un plugin o un'app scritta interamente da te, che non incorpora né deriva dal
  codice di OmniLocal AI, resta opera tua: puoi scegliere la licenza che
  preferisci, nei limiti di legge.
- Se la tua app incorpora codice di OmniLocal AI o ne è un lavoro derivato,
  oppure viene distribuita insieme al progetto (per esempio in `programs/` o
  in un pacchetto che include il software), si applicano gli obblighi della
  AGPL-3.0. In caso di dubbio, consulta un legale.

La licenza del singolo plugin/app può sempre aggiungere obblighi propri; non
può però togliere i diritti che la AGPL-3.0 garantisce sul software del
progetto.

### Posso ottenere una licenza commerciale?

Sì. La licenza commerciale è pensata per chi vuole incorporare, rebrandizzare,
white-label o offrire OmniLocal AI (o lavori derivati) come servizio hosted o
proprietario senza gli obblighi di disclosure della AGPL-3.0. Le condizioni
economiche e tecniche sono definite caso per caso dal manutentore: apri una
issue o contatta il manutentore tramite GitHub
(<https://github.com/todda98/omnilocal-ai>). Non usare indirizzi email non
pubblicati.

### Componenti e contenuti di terze parti

- Le dipendenze Python, npm, desktop e Android mantengono le rispettive
  licenze: l'inventario delle dipendenze dirette è in
  [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md); per l'elenco completo
  delle dipendenze transitive fanno fede i manifest e i lockfile.
- I modelli (LLM GGUF, TTS, diffusione immagini, embedding) **non** sono
  coperti dalla licenza di OmniLocal AI: leggi la licenza di ogni modello
  prima di usarlo, in particolare per uso commerciale.
- `llama.cpp`, Diffusers, Qwen3-TTS, LuxTTS, Piper, i server compatibili e gli
  eseguibili CLI esterni sono progetti separati con licenze proprie.
- I marchi e i loghi di terze parti appartengono ai rispettivi titolari.

### Perché esiste il CLA e cosa significa per chi contribuisce?

OmniLocal AI applica una doppia licenza: per poter distribuire un contributo
sia sotto AGPL-3.0 sia sotto licenza commerciale, il manutentore deve avere
diritti sufficienti sul contributo. Il [`CLA.md`](../CLA.md) concede al
manutentore una licenza di copyright non esclusiva (e un grant di brevetto)
sui contributi, lasciando all'autore il copyright e la possibilità di usare
altrove le proprie opere. Senza un CLA firmato, un contributo non può essere
unito se il progetto resta dual-licensed. Il testo del CLA va fatto rivedere
da un legale prima di richiederlo ai contributori.
