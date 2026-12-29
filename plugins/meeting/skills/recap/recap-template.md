# Recap template

Write the headings in the config's `language`, and keep the word `Recording:` as it is: `/meeting:prep` finds recaps by it. Follow the vault's own rules for the file name, frontmatter, title and links. Leave out a section or subsection with nothing in it, and `Mine` when `me` is empty, except `Lost passages`: say "none" there.

The first screen answers "what matters, what is mine, what is due". Keep the order. The callouts are Obsidian's; in a vault that is not Obsidian they still read as quotes.

One piece of work has one `- [ ]` across all recaps, because the open boxes are searched together. Work whose box is in an earlier recap is a plain `- ` line here, with a link to that recap. Every dispute has its line with both positions under Still open; when settling it is the user's work, the box is under Mine and the dispute is a plain `- ` line.

```markdown
---
<frontmatter the vault's rules ask for>
---

# <Meeting, date>

> [!important] Remember three things
> 1. <the most consequential decision, deadline or risk> [mm:ss]

## Mine

- [ ] <by when>: <work given to or promised by the person named in the config's `me`> [mm:ss]

## Dates

| Date | What | Who | At |
|---|---|---|---|
| Fri 15/01/2027 (8/12 lunar) | <what is due; not the lines under Mine> | <owner, or "nobody"> | [mm:ss] |

## Still open

### To follow

- [ ] <what>: <position A> / <position B>. Owner: <name> [mm:ss]

### Nobody has it

- [ ] <what>: <position A> / <position B> [mm:ss]

## Since the last meeting

- **<Topic>:** <what changed, or was promised and not done>

## Topics

### <Topic>

- <what was decided or not, and who said the deciding words> [mm:ss]

> [!info]- Source and reliability
> Recording: <file name of the recording, with extension> (or: From memory, no recording)
>
> <how the names were recognised, which file the [mm:ss] times belong to, misheard words read by context>
>
> **Lost passages:** [mm:ss] to [mm:ss]: <the topic before and after it>
```
