# Demo video script — 2 minutes 30 seconds

Narration in the left-hand blocks, what to show on screen in italics. Roughly 150 words per minute, which is a comfortable pace for AI voices.

**Before recording:** open the app, load account `72641`, and fill in the bracketed numbers below from your own screen. Don't guess them — read them off the app so the narration matches what the judges see.

---

## [0:00 – 0:14] Open

*Screen: the app, account 72641 loaded, no shock applied.*

> Four and a half thousand real bank customers. A million transactions. One question.
>
> If something goes wrong, how long do they last?

---

## [0:14 – 0:40] Know the customer

*Screen: slowly move the cursor down the statement rows as each number is named.*

> This is customer seventy-two six four one. In a normal month, [AMOUNT] comes in and [AMOUNT] goes out. They have [AMOUNT] put by.
>
> Right now there's no shortfall. More arrives than leaves, so their savings aren't going anywhere. Every figure here matches the judges' own definitions, calculated from this customer's own six years of history.

---

## [0:40 – 1:12] Take a shock

*Screen: click the "Job loss" preset. Let the chart animate. Then drag the bills slider to 15% and let it redraw.*

> Now the shock. They lose their job, and Employment Insurance pays fifty-five percent.
>
> *(pause for the redraw)*
>
> Their runway drops to [N] months. The red line is the new balance path, and where it crosses zero is the month the money runs out — [MONTH].
>
> And the size of the shock is adjustable. Household bills up fifteen percent on top, and the runway falls again to [N] months.

---

## [1:12 – 1:34] Make a plan

*Screen: scroll nothing — just move the cursor to the two plan panels.*

> So what should they do? On the left, the goal: save [AMOUNT] a month to build [N] months of cover. On the right, the backup: if the shock does hit, cutting [AMOUNT] of flexible spending buys [N] more months.
>
> Both from this customer's own numbers. Nothing generic.

---

## [1:34 – 2:04] The finding

*Screen: switch to the chart from `reports/figures/` showing default rate by volatility quartile. Hold it still — this is the slide that matters.*

> But here's what surprised us. The judges' runway is built from typical months, so it can't see how much a customer's income swings.
>
> And swing is what predicts failure. The customers with the least predictable income defaulted five and a half times more often than the steadiest. The size of their savings cushion barely separated them at all.
>
> So we added a second measure, using a lean month instead of a typical one. It ranks who actually defaulted at zero point seven five, against zero point six four for the standard runway. The confidence interval doesn't cross zero, so that gap is real.

---

## [2:04 – 2:20] The edge case

*Screen: type account `61810` and hit the job-loss preset. Let the pensioner banner appear.*

> One more thing. Seven hundred and forty of these customers live on a pension. Ask our engine to lay one of them off, and it says what a calculator wouldn't.
>
> *(pause — let the banner be read)*
>
> This customer has no job to lose.

---

## [2:20 – 2:30] Close

*Screen: back to the main view with both runway numbers visible.*

> The judges' runway is a fuel gauge. We built the check-engine light that sits next to it.

---

# Recording notes

**Two passes.** Record the screen first with no audio, going slowly and pausing where the script pauses. Add narration afterwards. Trying to do both at once means thirty takes.

**Pause on the redraws.** When you click a preset, let the chart finish animating before moving on. Dead air for one second looks confident; a cursor jittering while you talk looks rushed.

**Record at 1920×1080**, browser zoom at 100%, and close every other tab and notification. A Slack popup mid-demo is the classic ruin.

**Cursor movement is your pointer.** Move it deliberately to whatever the narration is naming, then stop moving it. Don't circle things.

## Text-to-speech tips

- **Write numbers the way you want them read.** "zero point seven five" reads better than "0.75". "fifty-five percent" is safer than "55%". I've already done this in the script above — keep it that way when you fill in the brackets.
- **Short sentences.** AI voices pace short sentences well and run long ones together.
- **Generate it in sections**, one per block above. Easier to re-do one line than the whole thing, and easier to align to the video.
- **Listen once before assembling.** Check your bracketed amounts read correctly — "$18,775" sometimes comes out as digits.
- **Pick a calm voice, not an energetic one.** This is a financial tool; enthusiasm reads as a sales pitch.

## Submission checklist

- [ ] Length between 2 and 3 minutes (the brief's requirement)
- [ ] The engine is visibly *running*, not described over slides
- [ ] Every number spoken matches what's on screen
- [ ] Exported at 1080p with no watermark
- [ ] Audio levels audible on laptop speakers
- [ ] Uploaded and the link tested in a private window before submitting
