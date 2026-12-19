# Andaaz Se - submission write-up (draft, edit before submitting)

**Problem.** Indian family recipes live in a grandparent's "andaaz": "chaar log ke liye do glass chawal", "jitna ganda utni baar dhona", "do seeti ke baad gas band", "thoda sa ghee". A grandchild cooking alone in a hostel cannot follow that from memory, and a normal transcription loses everything that was shown but not said.

**What we built.** A web app where you upload a home cooking video (Hindi/Hinglish) and get a step-by-step recipe card with a real video frame on every step, a "pehchaan" (how you know a step is done), and measures for vague amounts. Our demo is home pressure-cooker rice: 2 glass chawal for 4 people, washed about 4 times, 2 glass paani, gas off after 2 seeti; "do seeti" becomes a whistle counter in Cook Mode. Relative amounts other families use ("dugna paani", "ek ungli upar") are handled too: "dugna paani" after "do gilaas chawal" becomes 4 glass. The family reviews flagged steps ("Dadi se confirm karo") before the recipe is approved and shared. Cook Mode reads each step aloud and counts cooker whistles.

**How it works on AWS.**
- S3 upload triggers a Step Functions pipeline through EventBridge.
- A Lambda with ffmpeg splits audio and picks the sharpest frame in every 2 s window (phone videos are shaky).
- In parallel: Amazon Transcribe (hi-IN) produces word-timed text; a Map state sends frame batches to Amazon Nova 2 Lite on Bedrock, which returns ingredient, action, flame and a closed-vocabulary hand-quantity hint per frame (steel glass, katori, spoon, pinch) (Nova 2 Lite ignores audio, which is why Transcribe is separate).
- A Strands Agent (Bedrock, with a Guardrail) merges both timelines using tools (get_transcript, get_frames, find_said, normalise_quantity, flag_uncertain).
- A deterministic verifier checks every quote against the transcript and every visual hint against Nova's frames, and computes quantities only with a rules table (grain/water ratios, finger-joint water level, whistle counts included). The LLM never writes a number.
- DynamoDB stores recipes and every human correction; API Gateway + Lambda serve the React app (CloudFront, Cognito). Polly reads steps aloud. All infrastructure is one CDK stack.

**AI tools used.** Amazon Bedrock (Nova 2 Lite, Guardrails), Strands Agents SDK, Amazon Transcribe, Amazon Polly. Code written with the help of Claude Code (Anthropic).

**What's next.** Bilingual cards (Devanagari + Roman), PDF/WhatsApp export, per-family custom rules ("dadi ka chammach = 12 ml").
