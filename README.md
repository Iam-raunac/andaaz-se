# Andaaz Se

**Ghar ka andaaz, ab recipe mein.** Record any home cook (Dadi, Nani, Maa) making a dish while they talk in Hindi/Hinglish, and get a step-by-step recipe in clear English that a first-time cook can follow, with a real frame from the video on every step. Vague amounts like *"thoda sa ghee"* or *"ek mutthi dhaniya"* are turned into measures by fixed, auditable rules (never by the LLM), and anything uncertain is flagged for the family to confirm before the recipe is approved.

Built for **WeMakeDevs x AWS Winter Hacks 2026**.

## The problem

Family recipes in India mostly live in someone's hands, not on paper: a Dadi's gajar ka halwa, a Nani's dal, a Maa's rice. The cook says *"thoda sa ghee"* with a gesture the microphone can't capture, or *"do glass chawal, do seeti, baaki andaaz se"*, and only the video knows what that means. A first-timer cooking alone in a hostel has nothing to follow. Our demo video is the author's mother making pressure-cooker rice.

The output is in **clear English**. The cook's own Hindi words are kept only as quotes next to the computed amount (e.g. *2 glass* · "दो गिलास पानी"), so you can see where every number came from.

The hard part is joining **what was said** with **what was done** on one timeline:

| Layer | What it does | AWS service |
|---|---|---|
| **Listen** | Hindi/Hinglish speech to text, with a time for every word | Amazon Transcribe (`hi-IN`) |
| **Watch** | Describes the sharpest frame of every 2 seconds: ingredient, action, flame, and a *closed-vocabulary* hand-quantity hint | Amazon Bedrock, **Nova 2 Lite** (images; it does not hear audio, so Transcribe is needed) |
| **Line up** | An agent merges both timelines into steps, quotes the exact words for every amount, and flags doubts. Every step card shows **Heard** (transcript lines with times) next to **Seen** (the frame description), so you can check the alignment | **Strands Agents SDK** on Bedrock, with a Bedrock Guardrail |
| **Rules** | `thoda sa` + ghee -> `1-2 tbsp`, `do gilaas chawal` + `dugna paani` -> `4 glass`, `teen seeti` -> 3 whistles, etc. | Plain Python (`backend/andaaz/quantity_rules.py`) |
| **Human review** | Yellow "Check with the cook" steps must be confirmed or edited before approval. Recipes can be deleted (video, frames and share link included) | React app + API Gateway + DynamoDB |
| **Cook Mode** | One big step per screen, read aloud | Amazon Polly (Kajal, neural) |

## Architecture

```mermaid
flowchart LR
  U[Browser<br/>React on CloudFront] -- Cognito login --> API[API Gateway HTTP API<br/>JWT authorizer]
  API --> L[API Lambda]
  U -- presigned POST --> S3[(S3 media bucket)]
  S3 -- EventBridge<br/>Object Created uploads/* --> SF{{Step Functions}}
  SF --> X[Extract Lambda<br/>ffmpeg: audio.flac + sharp frames]
  X --> P{Parallel}
  P --> T[Amazon Transcribe hi-IN<br/>start + poll] --> TP[Parse transcript Lambda]
  P --> M[Map, max 5 at a time] --> N[Vision Lambda<br/>Bedrock Nova 2 Lite]
  TP --> A[Agent Lambda<br/>Strands Agent + Guardrail<br/>+ deterministic verifier]
  N --> A
  A --> D[(DynamoDB<br/>status REVIEW)]
  L --> D
  L --> PO[Amazon Polly]
  SF -. on error .-> F[status FAILED]
```

Everything is in one CDK stack: [`infra/andaaz_infra/stack.py`](infra/andaaz_infra/stack.py).

### Why the LLM never writes a number

The agent's output schema ([`RecipeDraft`](backend/andaaz/schema.py)) has **no numeric quantity field**. For each ingredient the agent can only give:

- `phrase_heard`: the exact words from the transcript (e.g. `थोड़ा सा अदरक`), and/or
- `visual_hint`: one value from a closed list that Nova reported for a frame (`spoon_heaped`, `grated_small`, `cup_full`, ...).

Then [`verifier.py`](backend/andaaz/verifier.py) checks every claim:

1. The quote must really be in the transcript near that step (fuzzy match for spelling, but number words must match exactly: "teen cup" never matches "do cup"). Otherwise it is dropped and the step is flagged.
2. The visual hint must really appear in a Nova frame near that step. Otherwise dropped and flagged.
3. The quantity is computed only by [`quantity_rules.resolve()`](backend/andaaz/quantity_rules.py), which returns a range, a unit and a rule id (e.g. `R-SMALL-FAT`, `V-SPOON_HEAPED-SWEETENER`, `S-EXPLICIT-CUP`).
4. Anything from a rule or a visual estimate gets a "Please confirm" flag. The API refuses to approve a recipe while any flag is open.

Every quantity on the card shows its source: *Said by the cook*, *Seen in video*, *Rule estimate*, *Confirmed by family*. The **"How was this made?"** panel shows the transcript, the frame descriptions and every tool call the agent made.

### Pipeline details

- **Shaky phone video**: for every 2 s window the extract Lambda decodes 4 candidate frames and keeps the sharpest (edge variance), then resizes to 512 px.
- **No Docker needed**: ffmpeg comes from the `imageio-ffmpeg` Linux wheel, and all Lambda bundles are built with `pip --platform manylinux2014_x86_64`, so `cdk deploy` works from a Mac.
- **Limits of a new AWS account**: the Map state runs at most 5 Nova calls at a time, with retry and backoff on throttling.
- **Transcribe**: `LanguageCode=hi-IN` by default. Set context `identifyMultipleLanguages=true` in `infra/cdk.json` to try `hi-IN` + `en-IN` language identification if Hinglish accuracy is poor.
- **Failure handling**: any error marks the recipe `FAILED` with the cause, visible in the app.
- **Observability**: X-Ray tracing on Step Functions and all Lambdas, CloudWatch logs (1 month retention).

## Repository layout

```
backend/
  andaaz/            shared package: quantity_rules, schema, transcript, vision, agent, verifier
  handlers/          Lambda entry points: extract, parse_transcript, vision_batch, agent, api
  requirements/      per-bundle requirements (core, extract, agent, dev)
  tests/             pytest: rules, transcript, verifier, vision parsing, agent tools, API (moto)
infra/               AWS CDK (Python) app
frontend/            React + Vite + Tailwind, Amplify Auth (Cognito)
scripts/             build_lambdas.sh, check_aws.py, process_video.py
docs/                demo script and submission write-up
```

## Deploy (macOS; Linux/WSL is the same)

Prerequisites: an AWS account, Python 3.12+, Node 20+, AWS CLI v2.

```bash
# 0. tools (once)
brew install awscli node python@3.12 jq
npm install -g aws-cdk

# 1. AWS credentials for us-east-1 (an IAM user with AdministratorAccess is simplest for a hackathon)
aws configure            # region: us-east-1, output: json

# 2. Python + frontend dependencies
make install

# 3. Check Bedrock (Nova 2 Lite), Transcribe and Polly from your account
make check

# 4. Unit tests (no AWS calls)
make test

# 5. One-time CDK bootstrap for this account/region
source .venv/bin/activate
cdk bootstrap aws://$(aws sts get-caller-identity --query Account --output text)/us-east-1

# 6. Build Lambda bundles + frontend, then deploy everything (~10 min the first time)
make deploy
```

`make deploy` prints `SiteUrl`. Open it, sign up with your email (Cognito sends a code), upload a video.

Test the pipeline without the web app (useful as a demo backup):

```bash
python scripts/process_video.py ~/Movies/chawal.mp4
```

Run the frontend locally against the deployed backend:

```bash
curl -s "$(jq -r '.AndaazSe.SiteUrl' cdk-outputs.json)/config.json" > frontend/public/config.json
make dev                 # http://localhost:5173
```

Delete everything: `make destroy`.

### Configuration (`infra/cdk.json` context)

| Key | Default | Meaning |
|---|---|---|
| `visionModelId` | `us.amazon.nova-2-lite-v1:0` | Frame descriptions (US cross-region inference profile; us-east-1 has no in-region endpoint for Nova 2 Lite) |
| `agentModelId` | `us.amazon.nova-2-lite-v1:0` | Model behind the Strands Agent |
| `transcribeLanguage` | `hi-IN` | Transcribe language |
| `identifyMultipleLanguages` | `false` | `true` = Transcribe picks between `hi-IN` and `en-IN` |
| `enableGuardrail` | `true` | Bedrock Guardrail on the agent |
| `frameIntervalSeconds` | `2` | One sharp frame every N seconds |

### Cost

For a 3 minute video: Transcribe about $0.07, Nova 2 Lite for ~90 small frames plus the agent well under $0.05, the rest within free tier. The API limits each user to 25 videos a day.

## API

All routes except `/shared/*` and `/rules` need a Cognito ID token (`Authorization: Bearer ...`).

| Method | Path | |
|---|---|---|
| POST | `/recipes` | create a recipe, returns a presigned S3 POST for the video |
| GET | `/recipes` | my recipes |
| GET | `/recipes/{id}` | status, recipe, frame URLs, video URL |
| GET | `/recipes/{id}/trace` | transcript, Nova frame descriptions, agent tool calls |
| PATCH | `/recipes/{id}/steps/{index}` | correct or confirm a step (optimistic locking) |
| POST | `/recipes/{id}/approve` | approve (refused while flags are open) |
| POST | `/recipes/{id}/speak` | Polly MP3 for a step (cached in S3) |
| POST | `/recipes/{id}/share` | read-only family link |
| GET | `/shared/{token}` | approved recipe, no login |
| GET | `/rules` | the full quantity rules table |

## AI tools used

- **Amazon Bedrock**: Nova 2 Lite (vision on frames, and the model behind the agent), Bedrock Guardrails.
- **Strands Agents SDK** (Python) for the merging agent, with structured output into a Pydantic schema.
- **Amazon Transcribe** (`hi-IN`) and **Amazon Polly** (Kajal).
- **AI coding assistant**: Claude Code (Anthropic) was used to write and test the code in this repository.

## License

MIT
