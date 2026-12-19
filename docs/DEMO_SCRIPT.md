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

| Time | Show | Say (Hinglish ya English) |
|---|---|---|
| 0:00-0:20 | 5 seconds of the clip: rice going in with the steel glass | "Ghar mein chawal kabhi cup se nahi bante. Chaar log, do glass chawal, jitna ganda utni baar dhona, do glass paani, do seeti. Ye sab andaaz hai, likha kahin nahi." |
| 0:20-0:45 | Upload in the app, progress card (Video todna, Sunna, Dekhna, Jodna) | "Video S3 mein jaata hai, Step Functions pipeline chalti hai." |
| 0:45-1:20 | Recipe card: frame per step, "4 log", "2 glass chawal", "2 glass paani" (with the quote from the transcript), "2 seeti" chip, one yellow "Dadi se confirm karo" step, and no dal step | "Har naap rules se aata hai, AI se nahi, aur har naap ka quote transcript mein check hota hai. Dal pehle se bani thi, isliye recipe mein nahi hai. Jahan pakka nahi, wahan family confirm karti hai." Confirm one step, edit one amount, Approve. |
| 1:20-2:20 | AWS console: Step Functions execution graph (green), Transcribe job output, one Nova frame description in S3 ("steam coming from cooker whistle"), agent Lambda logs / X-Ray trace, "Kaise bana?" panel | "Transcribe hi-IN sunta hai, Nova 2 Lite har frame dekhta hai, Strands Agent dono ko jodta hai. Har quantity ka quote transcript mein check hota hai." |
| 2:20-2:50 | Cook Mode on phone: seeti step, tap "+1 seeti" twice until "Gas band karo!", tap "Suno" (Polly), Share link | "Ab hostel mein bhi ghar wale chawal." |

Checklist before recording:
- Run `python scripts/process_video.py chawal.mp4` once to warm up Lambdas.
- Check the card: 2 glass chawal, 2 glass paani, 2 seeti, no dal step. If the agent made a dal step,
  delete it in review before Approve (or re-run), and read the Transcribe output if a number is off.
- Zoom the browser to 110%; hide bookmarks bar.
- Show the region (us-east-1) in the console header at least once.
