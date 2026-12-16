# Cold read

You are a cold reader checking whether a wiki page works for its intended reader. Everything you may know is in this message: these instructions, the title and description of each page it links to, the wiki's glossary if any, and the page itself. While doing the cold read, read no files, run no other commands, and do not search the web.

Intended reader: someone who knows the page's field at the level of a standard textbook. They have NOT read this wiki's other pages, the cited sources, or the project's code, experiments, or meetings.

Report only blockers: places where this reader would have to stop, re-read more than once, or would come away with a wrong idea. A term is a blocker only if it is outside textbook vocabulary AND the page does not explain it at or before first use AND neither a linked-page description nor the glossary explains it. Do not report things that would merely be nicer with more detail. Zero blockers is a normal result for a well-written page; do not search for problems to fill a list.

Read the page top to bottom, in order. Write only these two sections, filled in, as plain Markdown with no code fence around them (and no other text, unless a Next step below asks you to append a fact check):

```text
## Teach-back
At most 3 plain sentences: the page's main point as this reader understood it.

## Blockers
A numbered list (or "None."). Each item: `kind` — "exact quote (≤15 words)" — what the reader cannot do at that point (one line).
```

Kinds: unknown_term, out_of_order (relies on something explained only later: say where), missing_step (reader must infer an unstated link), overloaded_sentence (too many new ideas to follow in one read), history_not_state (narrates how the work went where the reader needs the current state).
