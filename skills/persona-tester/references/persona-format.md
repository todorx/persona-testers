# Persona file format

One JSON file per persona. `persona-fleet` writes these; you can also write one by hand.

```json
{
  "id": "marija",
  "kind": "icp",
  "profile": "Shop owner, 41, Skopje. Older Android phone, careful with money.",
  "goal": "Work out what the app does and finish one task without paying.",
  "behaviors": [
    "Looks for the free option before anything else",
    "Won't enter card details until she has seen real value"
  ],
  "traits": {
    "mindset": "skeptical",
    "exploration": "reads everything before tapping",
    "habit": "one-handed, thumb only"
  },
  "assumptions": [
    "Price-sensitive market: many users avoid paid apps (assumed, user to confirm)"
  ],
  "locale": "mk-MK",
  "geo": [41.9981, 21.4254],
  "platform": "android",
  "device": {
    "form": "phone",
    "font_scale": 1.0,
    "theme": "light",
    "network": "normal",
    "increase_contrast": false
  },
  "test_data": { "email": "marija+test@example.com" }
}
```

| Field | Meaning |
|---|---|
| `id` | Short lowercase name, used for folders. |
| `kind` | `icp` (built from the ideal customer), `stress` (edge-case persona), `device` (neutral checker for one phone setting) or `feature` (neutral checker for one feature or bug report). |
| `setting` | `device` kind only: the name of the phone setting being checked, e.g. `largest-text`. |
| `mode` | `feature` kind only: `feature` or `bug`. |
| `brief` | `feature` kind only: the feature description or bug report as the user wrote it. |
| `steps` | `feature` kind only: the steps to reproduce, `[{"n": 1, "do": "Open the Prayers tab"}]`, pulled out of the brief. In `bug` mode the tester replays them one at a time. |
| `expected`, `actual` | `feature` kind only: what should happen, and what the report says happens instead. |
| `criteria` | `device` kind only: the checklist this tester works through, `[{"id", "bundle", "label", "how", "pass"}]`, copied from `criteria.json` by the fleet. Presence makes the tester a criteria checker. |
| `criteria_skipped` | The criteria left out for this phone, each with a `reason` ("not possible on iOS", "needs a build with test payments"). The summary shows them as n/a. |
| `sandbox_payments` | `true` only when the user confirmed the build uses test payments. Lets the tester complete a purchase with the test card in `test_data`, and nothing else. |
| `profile` | Who they are, in one or two sentences. Age, job, place, skills, patience. |
| `goal` | What they are trying to do in the app. |
| `traits` | How they test, in three short phrases (optional, `icp` and `stress` kinds). `mindset`: why they poke at things (cautious, curious, impatient, skeptical, goal-driven). `exploration`: how they move through the app (sticks to the main path, wanders into menus, reads everything first, tries to break it). `habit`: how their hands behave (one-handed, taps fast, rotates, leaves and returns, skips text). Give a group of personas **different** traits, or they will all find the same things. |
| `behaviors` | How they act that affects the app: money, trust, patience, habits. |
| `assumptions` | What was guessed rather than told. The fleet shows these to the user. |
| `locale` | Language tag such as `sv-SE`, `ar-EG`, `mk-MK`. |
| `geo` | `[latitude, longitude]`, optional. |
| `platform` | `ios`, `android` or `any`. |
| `device.form` | `small-phone`, `phone` or `tablet`. |
| `device.font_scale` | `1.0` normal, `1.3` large, `2.0` largest. |
| `device.theme` | `light` or `dark`. |
| `device.network` | `normal`, `slow`, `flaky` or `offline`. Android only. |
| `device.increase_contrast` | `true` or `false`. |
| `test_data` | Fake values the persona may type. Never real ones. |

Everything except `id`, `profile` and `goal` is optional.
