# Demo video script (under 3 minutes)

Input video: the home pressure-cooker rice clip (2:42, vertical, recorded Dec 18). Upload the
original file from the phone, not the WhatsApp copy: WhatsApp shrinks it to 478x850, and Nova
reads sharper frames better. Record the screen at 1080p. Keep one recipe already processed as a backup.

The recipe (from the cook): 2 glass chawal for 4 people, wash about 4 times (depends on how dirty the
rice is), 2 glass paani, gas off after 2 seeti. The dal was made earlier: the app should ignore it.

| Clip time | What happens |
|---|---|
| 0:00-0:25 | 2 glass chawal measured from a thali with a steel glass into the pressure cooker |
| 0:25-0:40 | Rice washed under the tap (about 4 times) |
| 0:40-0:55 | 2 glass paani added with the steel glass, lid goes on |
| 0:55-1:45 | Cooker on the gas, whistle and steam (around 1:15), gas off after 2 seeti |
| 1:45-2:15 | Dal (made earlier) ladled out: not part of this recipe |
| 2:15-2:42 | Cooker opened, rice ready |

| Time | Show | Say (English, Hindi only as quotes) |
|---|---|---|
| 0:00-0:20 | 5 seconds of the clip: rice going in with the steel glass | "Every home cook, Dadi, Nani or Maa, cooks by andaaz. My mother says: 'chaar log, do glass chawal, jitna ganda utni baar dhona, do glass paani, do seeti'. None of it is written down." |
| 0:20-0:45 | Upload in the app, progress card (Split, Listen, Watch, Line up) | "The video goes to S3 and a Step Functions pipeline starts." |
| 0:45-1:20 | Recipe card in English: frame per step, "Serves 4", "2 glass rice", "2 glass water" with the Hindi quote next to it, "Done when: the wash water runs almost clear", the Heard / Seen box on one step, "2 whistles" chip, one yellow "Check with the cook" step, and no dal step | "Every amount comes from rules, not from the AI, and every quote is checked against the transcript. Heard and Seen show how her words line up with what the camera saw. The dal was made earlier, so it is not in the recipe. Where we are not sure, the family confirms." Confirm one step, edit one amount, Approve. |
| 1:20-2:20 | AWS console: Step Functions execution graph (green), Transcribe job output, one Nova frame description in S3 ("steam coming from cooker whistle"), agent Lambda logs / X-Ray trace, "How was this made?" panel | "Transcribe listens in Hindi, Nova 2 Lite looks at every frame, and a Strands Agent lines the two up. Every quantity's quote is checked against the transcript." |
| 2:20-2:50 | Cook Mode on phone: whistle step, tap "+1 whistle" twice until "Turn the gas off!", tap "Listen" (Polly), Share link | "Now Maa's rice works in a hostel too. Same for Dadi's halwa or Nani's dal." |

Checklist before recording:
- Run `python scripts/process_video.py chawal.mp4` once to warm up Lambdas.
- Check the card: 2 glass chawal, 2 glass paani, 2 seeti, no dal step. If the agent made a dal step,
  delete it in review before Approve (or re-run), and read the Transcribe output if a number is off.
- Zoom the browser to 110%; hide bookmarks bar.
- Show the region (us-east-1) in the console header at least once.
