# Asking about the ideal customer

The goal is to know **who will really use the app and how people like them behave**,
with as little effort from the user as possible. Two questions, never more than one
follow-up.

## The two questions

1. **Document (optional).** "Do you have a document about your customers (brief, pitch,
   personas, a PRD)? Give me the path or say skip."
2. **Ideal customer (always).** "Who is your ideal customer, and in which country or market?
   One line is fine."

If a document already answers question 2, do not ask it cold. Say what you read and ask for
a yes: "From your brief I read: small shop owners in North Macedonia, price-sensitive. Right?"

Ask a follow-up only if something would change which personas you build (for example, the
country is missing, or the app has two very different user types). One question, in plain words.

If the user says "you decide" or "skip": infer from the app's README, store listing, onboarding
text and translations, and state the assumption in one line.

## Reading the app and the document

Look for: who it is for, what they pay for, which languages and countries appear, whether
there is a free tier, how sign-up works, what payment methods exist. Quote nothing private
onwards; use it only to shape personas.

## The market lens

When building the personas, think through how people **in that market** use apps. These are
the things that most often change how someone behaves in an app:

- **Paying:** do they pay for apps at all? Free tier first? Trial fatigue? Which payment
  methods do they have and trust (cards, local banks, cash on delivery, carrier billing)?
- **Trust:** do they hesitate to give an email, phone number, or card to an unknown app?
  Do they expect to see value before signing up?
- **Language:** the main language and any second one; Latin or Cyrillic or other script;
  how well the app's languages cover them.
- **Phones and connection:** typical devices (older or cheaper Android, small screens, low storage),
  mobile data caps, patchy connection.
- **Skills and patience:** comfort with apps, reading level, one-handed use, large text.
- **Context:** shared family phone, use at work, time of day.

Pick the few that matter for **this** app. Turn each into something a tester can act on:

| Instead of | Write |
|---|---|
| "Macedonians don't like paying" | "Looks for the free option first; won't enter a card before seeing real value" |
| "Older people can't use apps" | "74, low vision, uses the largest text, reads every word, afraid of tapping the wrong thing" |

## Be honest about what you know

- Everything you infer about a country or group is an **assumption**. Mark it "(assumed)" in
  the table you show, so the user can correct it.
- Keep to behaviour that affects the app. No stereotypes about people, no demeaning generalisations.
- If you are not confident, say so and ask rather than assert. The user knows their market.
- Make each persona a believable individual (a name, an age, a place, one concrete goal),
  not a category.

## Traits: how each person tests

Besides who they are, give each persona three short `traits` (see `persona-format.md`): a **mindset**, an
**exploration** style and a **habit**. Spread them across the group so the personas explore in different
ways. They shape how the tester moves through the app, not what you show the user, so keep them out of the
table.

## Saving it

After the user confirms, offer once: "Save this customer profile so next time I only ask if
it's still right?" Save it as `.persona-testers/icp.md` in the project: a few lines in the
user's own words plus the confirmed assumptions.
(`/test-init` may already have saved the user's one-line answer there. Then show it, ask "Still right?",
and only ask the other question if it is missing.)

## A good draft to show

```
Here's who I'll test as. Fix anything that's wrong:
 1. Marija, 41, Skopje: shop owner, older Android. Looks for the free option first (assumed)
 2. Goran, 55, Bitola: distrusts entering a card, weak connection (assumed)
 3. Ana, 27, Tetovo: uses the app in Albanian, one-handed, in a hurry
 4. Elena, 34, Ohrid: reads Cyrillic, wants to pay by local bank (assumed)
 + 2 edge-case testers: largest text and right-to-left
Running 2 phones at a time, about 25 minutes. Say go, or tell me what to change.
```
