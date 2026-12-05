# Design notes

**Idea:** a thali. A plate with three small bowls (protein, carbs, fat) and a well in the middle
(calories). They fill as the day is logged. The same plate is the landing hero, the onboarding preview and
the Today screen, so the product explains itself with one picture.

**Direction.** TasteSkill set the bar for craft (real type scale, no template gradients, no emoji,
motion that means something). Its landing-page layouts were not forced onto the app screens: the landing
page is a composed page; Today, Diary, Foods, Movement, Weight and You are working screens with plain,
dense, predictable layouts.

- Colour: warm ground `#edefe6`, deep green field `#16342a`, one red accent `#d2381f` for the single main action
  and for "over target". Macro tones (green, turmeric, slate) are used only for data.
- Type: Fraunces for numbers and headings, Hanken Grotesk for everything you read and tap. Sentence case.
- Surfaces are tone steps, not lines or shadows. Buttons are pills. Navigation is text.
- Motion: transform and opacity only. Bowls fill, numbers count up, sections rise in once. All of it
  stops under `prefers-reduced-motion`.
- Charts are SVG with no gridlines; the weight chart is keyboard-operable and reads out each point.

## Usability rules that beat looks

- Every control has a visible label and a focus ring; dialogs are native `<dialog>` (focus trap, Esc).
- Every list and every request has a loading, empty and error state; errors say what to do next.
- Destructive actions ask first. Forms keep what you typed when the server says no.
- Numbers shown are the server's numbers; the app never recomputes nutrition.

## What is not here

No photographs (everything is drawn in SVG), no dark-mode toggle, no offline mode, no push reminders.
