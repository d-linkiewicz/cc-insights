# Calculations

How every value in the dashboard is computed: as a formula, with an example and a short reason
why the formula measures what it should.

Code: [analyze.py](../cc_insights/analyze.py) (counting) → [dashboard.py](../cc_insights/dashboard.py) (key figures) → [template.html](../cc_insights/template.html) (arrows, colors, shares).

Formulas render on GitHub and in most Markdown previews.

---

## 0. Notation

| Symbol | Meaning |
|---|---|
| $E$ | all events (lines) from `~/.claude/projects/**/*.jsonl` |
| $t(e)$ | timestamp of an event, in local time |
| $s(e)$ | `sessionId` of an event |
| $\text{W}(t)$ | ISO week of $t$, e.g. `2026-W50` |
| $U$ | your own messages (see 1.1) |
| $A$ | Claude's replies (`type == "assistant"`) |
| $\lvert X \rvert$ | number of elements of $X$ |

**Main session:** events with `isSidechain == false`. Subagents have `isSidechain == true`.

---

## 1. Basic counts

### 1.1 Your messages

An event $e$ belongs to $U$ if **all** of these hold:

1. `type == "user"`
2. not a subagent line (`isSidechain` false)
3. not a tool result (no `toolUseResult` field)
4. text not empty
5. text does not start with `<` (system texts like `<command-name>`) and not with `[Request interrupted`

$$\text{Messages}(w) = \lvert \{ e \in U : \text{W}(t(e)) = w \} \rvert$$

**Why:** the session log also stores every tool result as `type: "user"`.
Without condition 3, every tool call would count as a message from you. Condition 5 filters out texts
that Claude Code inserts itself.

### 1.2 Tool calls

Every block `content[i]` with `type == "tool_use"` in a reply counts once.
Tools named `mcp__<server>__<tool>` are counted together as "MCP" and additionally under the server `<server>`.

$$\text{Tools}(w) = \sum_{\text{tool } k} n_k(w)$$

### 1.3 Tokens – without double counting

One reply from Claude is often spread over **several** lines (one content block per line), and every line carries the same `usage`.
So only the **first** line of each `message.id` counts:

$$M = \{ \text{first line of each } \texttt{message.id} \}$$

For each reply $m \in M$:

| Quantity | Formula |
|---|---|
| Input $I(m)$ | `input_tokens` + `cache_creation_input_tokens` |
| Output $O(m)$ | `output_tokens` |
| Cache $C(m)$ | `cache_read_input_tokens` |

$$\text{Tokens (M)}(w) = \frac{1}{10^6} \sum_{m \in M_w} \big( I(m) + O(m) + C(m) \big)$$

Tokens are stored per project as `[input, output, cache]`. Subagent replies are included here
and also counted separately (see 3.3). The "Models" chart counts the replies in $M$ per model.

**Proof that nothing is counted twice:** the set `seen` holds every `message.id` already counted.
A line is only counted if its ID is **not** in `seen`; afterwards the ID is added.
So every ID is counted at most once. ∎

**Example:** a reply with text + 2 tool calls is stored in 3 lines with `output_tokens: 500` each.
Without the check: 1,500. With the check: 500 (correct).

---

## 2. Time

### 2.1 Active time of a session

Let $t_1 \le t_2 \le \dots \le t_n$ be the sorted timestamps of all main-session events of a session $s$.
With the break limit $P = 30$ minutes:

$$\text{active}(s) = \sum_{i=1}^{n-1} \Delta_i \cdot \mathbb{1}[\Delta_i \le P], \qquad \Delta_i = t_{i+1} - t_i$$

The result is rounded to whole minutes.

**Example:**

| Event | Time | Gap | counts? |
|---|---|---|---|
| 1 | 10:00 | – | – |
| 2 | 10:05 | 5 min | yes |
| 3 | 10:20 | 15 min | yes |
| 4 | 11:30 | 70 min | **no** (break) |
| 5 | 11:40 | 10 min | yes |

$\text{active} = 5 + 15 + 10 = 30$ minutes, although the session was open for 100 minutes.

**Property 1 – active time is never longer than the session:**

$$\text{active}(s) \le \sum_{i=1}^{n-1} \Delta_i = t_n - t_1$$

Proof: every term is either $\Delta_i$ or $0$, and $\Delta_i \ge 0$ because the times are sorted.
The right-hand sum telescopes: all inner $t_i$ cancel out. ∎

**Property 2 – a long break does not distort the result:** if you leave a session open overnight,
the gap is $> P$ and drops out of the sum. The night does not count as work.

**Limit of the method:** reading for 40 minutes without typing while Claude does nothing
counts as a break. Active time is therefore rather a **lower bound**.

### 2.2 Weekly values from active time

Every session counts in the week of its **first** event: $w(s) = \text{W}(t_1)$.
So a session running past midnight from Sunday to Monday is not split across two weeks.

| Value | Formula |
|---|---|
| Sessions | $\lvert S_w \rvert$ |
| Active hours | $\frac{1}{60} \sum_{s \in S_w} \text{active}(s)$, rounded to 0.1 |
| Longest session | $\max_{s \in S_w} \text{active}(s)$ |
| Avg session | $\left\lfloor \frac{\sum \text{active}(s)}{\lvert S_w \rvert} \right\rfloor$ minutes |
| Active hours per project | sum of $\text{active}(s)$ over all sessions whose first recorded `cwd` belongs to the project |

### 2.3 Response time (median)

Per session, your messages ($u$) and main-session replies ($a$) are sorted by time.
For each message $u_j$:

$$d_j = t(a_{\text{last}}) - t(u_j)$$

Here $a_{\text{last}}$ is the **last** reply **before** your next message $u_{j+1}$.
If there is no reply in between, $d_j$ is dropped. $d_j$ counts in the week of $u_j$.

**Example:**

```
10:00:00  u  "Fix the test"
10:00:04  a  (text)
10:00:09  a  (tool call)
10:00:31  a  (done)            ← last reply
10:07:00  u  "Thanks, now …"
```

$d = 10{:}00{:}31 - 10{:}00{:}00 = 31$ s. The 6½ minutes until your next message do not count.

**Why the last and not the first reply:** the first reply arrives after a few seconds, even if Claude then
works for another 5 minutes. The goal is to measure **when Claude is done**.

**Why median instead of mean:** let the response times of a week be sorted, $d_{(0)} \le \dots \le d_{(n-1)}$:

$$\text{Response time}(w) = d_{(\lfloor n/2 \rfloor)}$$

With an even count this is the upper of the two middle values. The result is rounded to whole seconds.

Example with 5 values: 10 s, 12 s, 15 s, 20 s, 1,800 s (one long agent run).

- Mean: $(10+12+15+20+1800)/5 = 371.4$ s → looks like 6 minutes
- Median: $d_{(2)} = 15$ s → the typical reply

**Property:** the median does not change if the largest value is made arbitrarily larger.
Proof (for $n \ge 3$): the largest value is at position $n-1$, the median at position $\lfloor n/2 \rfloor < n-1$.
Making the largest value larger does not change the order, so position $\lfloor n/2 \rfloor$ keeps the same value. ∎
For $n = 2$ this does not hold: there the upper median is the largest value itself.

### 2.4 Rhythm

| Value | Formula |
|---|---|
| Messages per day | $\text{Messages}(w)$ / number of days in $w$ with at least one message, rounded |
| Avg characters | $\left\lfloor \frac{\text{characters of all messages in } w}{\text{Messages}(w)} \right\rfloor$ |

---

## 3. Code and tools

### 3.1 Lines of code

$\text{L}(x)$ = number of lines in text $x$ (0 for empty text).

| Tool | Lines added | Lines removed |
|---|---|---|
| Edit | $\text{L}(\texttt{new\_string})$ | $\text{L}(\texttt{old\_string})$ |
| Write | $\text{L}(\texttt{content})$ | 0 |

Lines are stored per project (`lines`: project → `[added, removed]`). "Lines of code per project" shows added + removed.

**Property 1 – the net change is exact.** Edit replaces `old_string` with `new_string`.
Afterwards the file has exactly $\text{L}(\text{new}) - \text{L}(\text{old})$ more lines.
So added − removed is the real change in line count (also for Write into a new file). ∎

**Property 2 – the individual values are an upper bound.** If an Edit changes 1 character in a 10-line block,
it counts as +10 / −10, although `git diff` shows only +1 / −1. The value therefore measures
**how much text Claude wrote**, not how many lines really changed.

Write to an existing file counts all its lines as added, but the old lines are not counted as removed.

### 3.2 Commits

Counted are the matches of the pattern `git … commit` in Bash commands, with no `|`, `;`, `&` or line break in between.
A command like `git commit -m a; git commit -m b` counts twice.

So this counts **attempts**, and the value is a rough guide:

- A commit that fails in a pre-commit hook still counts.
- The pattern only requires `commit` somewhere after `git` in the same sub-command.
  So `git log --grep commit` counts as well.

### 3.3 Subagents, web, compactions

| Value | Formula |
|---|---|
| Subagents | $n_{\text{Agent}} + n_{\text{Task}}$ |
| Their tokens (M) | $\sum (I + O + C)$ over replies with `isSidechain == true`, in millions |
| Web | $n_{\text{WebSearch}} + n_{\text{WebFetch}}$ |
| Compactions | number of events with `subtype == "compact_boundary"` |

### 3.4 Cache rate

$$\text{Cache rate}(w) = \frac{\sum C}{\sum I + \sum C} \cdot 100\ \%$$

rounded to a whole percent.

**What it means:** the denominator is all input Claude read. The numerator is the part of it
that came from the cache. Output is not included, because output never comes from the cache.

**Example:** $I = 2$ M, $C = 38$ M → $38 / 40 = 95\ \%$.
Long sessions have a high rate, because the conversation so far is read from the cache again for every reply.

**Bounds:** $0 \le$ rate $\le 100\ \%$, because $0 \le C \le I + C$. If $I + C = 0$ the value is undefined and shown as "–".

---

## 4. Quality

### 4.1 Errors and rejections

A `tool_result` with `is_error == true` is

- a **rejection** if its text contains "The user doesn't want to proceed" or "Permission for this action was denied",
- otherwise an **error**.

The two are mutually exclusive, so errors + rejections = all `is_error` results.

**Interrupts:** main-session messages that start with `[Request interrupted` (you stopped Claude with Esc).

### 4.2 Error rate per tool

Via `tool_use_id`, every error is assigned to the tool that caused it (`?` if the call is not found):

$$\text{rate}_k = \frac{\text{errors}_k}{\text{calls}_k} \cdot 100\ \%$$

**Example:** Bash has 600 calls and 30 errors → $30 / 600 = 5.0\ \%$.

If a tool has no recorded calls in the shown weeks, its error count is used as the denominator (100 %).

**MCP tools:** calls are only counted together under "MCP", not per tool. So when shown, the errors of all
`mcp__…` tools are grouped under "MCP" as well:

$$\text{rate}_{\text{MCP}} = \frac{\sum_{k \text{ starts with } \texttt{mcp\_\_}} \text{errors}_k}{\text{calls}_{\text{MCP}}}$$

That way numerator and denominator are on the same level; a single MCP tool divided by itself would always give 100 %.

### 4.3 Repeated errors

Every call gets a label, e.g. `Bash: npm test` or `Edit: ~/code/webshop/src/cart.ts` (Bash commands are cut to 70 characters).
For every pair (session, label), $f$ = number of errors.

$$\text{repeated}(\text{label}) = \sum_{\text{sessions}} (f - 1) \quad \text{for } f \ge 2$$

The value is stored in the week of the first of these errors. The dashboard shows $\text{repeated} + 1$,
i.e. the total number of errors if it was a single session.

**Why $f - 1$:** the first error is normal. Only from the second error with the **same** call on has Claude repeated something
instead of fixing the cause.

---

## 5. Cost equivalent

Claude Code writes lines `type: "cost-state"` with `totalCostUSD`, a **running total** per session.

$$\text{Cost}(s) = \max_{e \in s} \texttt{totalCostUSD}(e)$$

$$\text{Cost}(w) = \sum_{s \in S_w} \text{Cost}(s)$$

Each session counts in the week it started (see 2.2). The weekly sum is stored with 2 decimals; the tile shows whole dollars.

**Why maximum instead of sum:** a running total only goes up. For the values \$0.10 → \$0.25 → \$0.40
the sum would be \$0.75 (wrong), the maximum \$0.40 (correct = final value).

**Proof:** for a non-decreasing sequence $c_1 \le c_2 \le \dots \le c_n$, $\max_i c_i = c_n$, the final value. ∎

The value is a price at **API rates**. On a subscription you do not actually pay it. It only shows how much compute you used.

---

## 6. Comparison, streak, colors

### 6.1 Arrows in the tiles

$a$ = second-to-last finished week, $b$ = last finished week (the most recent stored weeks other than the current one):

$$p = \frac{b - a}{a}$$

| Condition | Display |
|---|---|
| $\lvert p \rvert < 0.05$ | → (practically the same) |
| $p \ge 0.05$ | ↑ |
| $p \le -0.05$ | ↓ |
| $a = 0$ or no value | – |

**Why the current week is left out:** on a Wednesday the current week has only about 3/7 of its data.
A comparison would almost always show ↓ although nothing changed.

**Why 5 %:** small fluctuations should not trigger an arrow.

### 6.2 Streak

$D$ = set of all days with at least one of your messages (over all stored weeks).

**Current streak:** start day $t_0$ = today if today $\in D$, otherwise yesterday. Then:

$$\text{current} = \max \{ k : t_0, t_0 - 1, \dots, t_0 - (k-1) \in D \}$$

**Why from yesterday:** at 8 a.m. you have not typed anything today yet. Without this rule the streak would show 0 although it is still running.

**Record:** the longest run of consecutive days in $D$. The days are walked in sorted order:
if the gap to the previous day is exactly 1 day, the counter grows by 1, otherwise it restarts at 1. The record is the largest counter value.

**Proof that this is correct:** every maximal run of consecutive days is counted exactly once from start to end.
At the end of the run the counter equals its length. So the maximum over all counter values is the longest run. ∎

### 6.3 Heatmap color

For a cell with $v$ messages and the largest cell $v_{\max}$:

$$\text{level}(v) = \begin{cases} 0 & v = 0 \\ \max\left(1, \left\lceil 5 \cdot \frac{v}{v_{\max}} \right\rceil\right) & v > 0 \end{cases}$$

So every cell with at least one message is visible (level ≥ 1), and only the fullest cells reach level 5.

### 6.4 "Other" in tool calls

$$\text{Other}(w) = \text{Tools}(w) - \sum_{k \in \text{top 5}} n_k(w)$$

The top 5 are chosen over **all shown weeks**, so every column uses the same colors.

---

## 7. Storing without data loss

Claude Code deletes session files after about 30 days. That is why `analyze.py` stores every week in `weeks.json`.
For a week $w$ with stored state $\text{old}$ and newly counted state $\text{new}$:

$$\text{stored}(w) = \begin{cases} \text{new} & \text{if } \text{Tools}(\text{new}) \ge \text{Tools}(\text{old}) \\ \text{old} & \text{otherwise} \end{cases}$$

**Property:** the stored number of tool calls of a week grows or stays the same with every run.

**Proof:** if $\text{new}$ is taken, then $\text{Tools}(\text{new}) \ge \text{Tools}(\text{old})$ by the condition.
Otherwise $\text{old}$ stays, with the same value. In both cases the value does not decrease. ∎

**Consequence:** if the session files of an old week are already partly deleted, the new run counts less, and the old, complete state is kept.

**Limit:** only the number of tool calls is checked. A week's state is always taken or kept as a whole; single values are never mixed.
