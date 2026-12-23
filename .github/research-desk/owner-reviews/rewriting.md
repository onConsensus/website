# Rewriting the four drafted articles

On 23 December 2026 the owner decided to rewrite these articles, because section 06 of the public standards says no
piece is written by a language model. This file says what the checker needs. It suggests no wording.

| Article | Issue | Words now | Marked values | Tables | Can be finished |
| --- | --- | ---: | ---: | ---: | --- |
| `_drafts/experiment-checkpoint-cadence.md` | #132 | 2,737 | 24 | 3 | Now. Dated 15 January 2027 |
| `_drafts/experiment-validator-return.md` | #130 | 2,113 | 15 | 2, and 1 figure | Now. Needs a new date |
| `_drafts/experiment-penguin-shift-ranking.md` | #134 | 4,322 | 11 | 14 | Now. Needs a new date |
| `_drafts/experiment-randomized-response-participation.md` | #133 | 2,332 | 16 | 2 | After the owner's replication. Needs a new date |

Word counts include tables and code. Marked values are the `data-result` spans, in the excerpt and the body.

## What you can change

Everything that is not a marked value or a table: title, headings, order, paragraphs, notes. The checker was run on a
copy of each article with all of its body prose replaced, and all four passed.

## What must stay

| Part | Rule |
| --- | --- |
| `<span data-result="…">…</span>` | Keep every one, add none, and leave its text unchanged. You can move it anywhere in the body |
| Spans in the excerpt | They stay in the excerpt, and the excerpt stays on one line |
| Tables | Keep the cells and the `{: data-result-table="…"}` line below each table |
| Title and subtitle | No HTML. A number that is not registered in `claims.json` is refused, also when it is written as a word |
| Cadence subtitle | It must contain "every 3 entries" and "every 2 entries", unless `claims.json` changes too |
| Validator figure | Keep the `<figure>` block |
| `slug`, and the `experiments` tag | Unchanged |

If you want to drop or repeat a marked value, mark the place with a note. `claims.json` then has to change with it.

## What the checker does not catch

- **A wrong number without a marker.** An invented figure added to the body passed. Take each unmarked number from
  `result.json` or the protocol.
- **A claim wider than the evidence.** Keep the registered narrowest sentence of each protocol, or list each change of
  its wording as a deviation.
- **A hypothesis that failed.** Cadence H2 fails for the smallest scale, and the participation and penguin limits belong
  in the text. The review pack of each study lists them.

## When a text is ready

1. Remove the "Experimental research draft" banner and the comment that says a Claude session drafted the text. Leave
   the comment's technical notes.
2. Set `date:` in the same edit. A release must follow within seven days after that date.
3. Run the check:

   ```bash
   python3 scripts/run_experiments.py --study experiment-checkpoint-cadence
   ```

4. After the merge, a new evidence package is archived and the candidate is rebuilt from it.

Machine tools may still help with search and with copy-editing of your own prose; section 06 allows that. They may not
write the analysis.
