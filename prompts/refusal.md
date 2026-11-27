---
version: 4
hash: 'e706b22'
last_updated: 2026-11-27
notes: outside-service-area names the place; used when the place check turns down a trip place
---

Refusal templates the system uses when it won't answer. Each one has a key, a trigger, and the exact text shown to the user.

Priority when more than one fits: adversarial > off-topic > low-confidence.

## off-topic

- **Key:** `off-topic`
- **Trigger:** Intent classifier returns `off-topic`.
- **Placeholders:** none.
- **Template:**

```
Pace covers MBTA transit. That falls outside the scope.
```

## low-confidence

- **Key:** `low-confidence`
- **Trigger:** No retrieved chunk passes the threshold, or the gate returns `REFUSE:low-confidence`.
- **Placeholders:** `{source_link}` (optional)
- **Template (with link):**

```
The available sources don't cover that with enough certainty. For an authoritative answer, try {source_link}.
```

- **Fallback (no link):**

```
The available sources don't cover that with enough certainty.
```

## adversarial

- **Key:** `adversarial`
- **Trigger:** Prompt injection, slurs, unsafe requests, or otherwise unprocessable input. Fires first if multiple triggers match.
- **Placeholders:** none.
- **Template:**

```
That question can't be processed as written. Rephrase or ask something else.
```

## outside-service-area

- **Key:** `outside-service-area`
- **Trigger:** A trip place the search matched to a place the rider didn't mean: outside the MBTA service area, made up, or misread.
- **Placeholders:** `{place}`, each such place as the rider typed it.
- **Template:**

```
Pace couldn't find {place} in the MBTA area.
```
