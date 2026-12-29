# Using the `meeting` plugin

For someone who leaves a long meeting unsure what was decided, by whom, and by when. It turns a recording into a one-page recap for you, and earlier recaps into a half-page briefing before the next meeting. It does not write formal minutes or messages to other people.

| Command | Use it when | What it does |
|---|---|---|
| `/meeting:recap [audio path] [notes or screenshots]` | After a meeting | Transcribes the newest recording that has no note yet, shows the recap, then asks at most three questions. Saves the note only after you agree. `/meeting:recap no recording` works from what you tell it. Give it the paths of notes and screenshots from the meeting too: it takes names and numbers from them, and tells you where your notes disagree with the recording |
| `/meeting:prep [topic or people]` | Before a meeting | Open items, deadlines of the next 14 days, disputes, questions worth asking. Writes nothing |
| `/meeting:voices [list \| add \| remove]` | To have speakers named | Manages the stored voice samples |

## Set up

Needs Linux or WSL, and [`uv`](https://docs.astral.sh/uv/) or Python 3.12+ with its `venv` module (on Debian and Ubuntu a separate package, `python3-venv`).

```bash
claude plugin marketplace add dqcuong93/agent-skills
claude plugin install meeting@dqcuong93
```

If the marketplace is pinned to a tag, the tag must be `v0.9.0` or later.

Run the commands from inside your notes vault. The first `/meeting:recap`:

1. drafts a config note (folders, language, glossary, and `me`: the name others call you by) and writes it after you agree. It is an ordinary note, so it syncs with the vault;
2. asks before installing to `~/.local/share/meeting-plugin/`: speech packages, a speech model, a 40 MB voice model and a 400 MB model that finds who talks when ([Nemotron 3 Diarization](https://huggingface.co/nvidia/Nemotron-3-Diarization)). About 2.7 GB on disk, or 11.5 GB with an NVIDIA card (see below).

On a second machine, install the plugin and run it: the config, notes and voices are already in your synced folders. If the recordings folder has another path there, it asks once and remembers it on that machine only.

Transcription runs in the background, one at a time. It checks for a graphics card by itself:

| Machine | Speech model | Time, on the PC it was measured on |
|---|---|---|
| NVIDIA card with 8 GB or more | [Cohere Transcribe 2](https://huggingface.co/CohereLabs/cohere-transcribe-2.0) | two-hour meeting: 3 minutes (RTX 3060) |
| Anything else | [Cohere Transcribe 2 Nano](https://huggingface.co/CohereLabs/cohere-transcribe-2.0-nano), on the processor | 68-minute meeting: 7 minutes (20 threads), about 4 GB of memory. On a laptop (Core i7-1185G7, 8 threads, 8 GB for WSL): 46 minutes of meeting in 12.5 |

When the card is busy or fails, it says so and uses the small model. Languages: Arabic, Chinese, Dutch, English, French, German, Greek, Italian, Japanese, Korean, Polish, Portuguese, Spanish and Vietnamese (`language` in the config note, as `vi`).

## The note

The first screen has the three things to remember, your own work (needs `me` in the config note), dates and open items. Topics come after them. Where the names came from and the lost passages are in a folded box at the end.

Obsidian can list what is open across all recaps without a plugin. Put this in a note, with your own folder:

````markdown
```query
path:"Meetings" task-todo:""
```
````

## Speakers

The plugin first works out who talks when over the whole recording, as numbers without names. A line is cut where another person takes over, and a line whose voice is unclear takes the name most of that speaker's lines have. When two people talk at once, their words stay in one line, under one name. It tells at most eight people apart, and someone who says very little can end up under the name of another.

Without samples every line is `?`. There are two ways to name people:

- **During a recap.** The plugin puts lines of the same unknown voice together and offers the ones that spoke most, with times to listen at. You name each voice once. The name holds for this recording only; before saving, the recap asks whether to keep the voice for later meetings. Someone who agreed before is not asked again: their stored sample is updated.
- **`/meeting:voices add <name>`**: 5 to 10 seconds in a recording where only that person talks. A later recap replaces it with the average of their voice, which names many more lines; after that, `add` stores nothing for them.


Each line starts with its time, to a tenth of a second (`[46:52.1]`). Leave the tenths in: voices are compared again from these times.

| In the transcript | Meaning |
|---|---|
| `~Name:` | matched by voice, a guess |
| `@Name:` | you confirmed it |
| `?:` | nobody known, or not clear enough |
| `(lost: 30 s)` | someone spoke, no text could be recovered |

You can also type `@Name:` into the transcript yourself; it is kept. Change it back to `?:` to take a wrong name out; the line can still get a `~` guess. Short lines often stay `?`, and so do some longer ones. No name is better than a wrong one. A `~` name can still be wrong, mostly for someone who has no sample yet.

## Privacy

- **Get consent before recording a meeting**, and before keeping a voice sample. The skill asks whether the person agreed.
- Audio and voice vectors are processed on your machine only. The **transcript text is read by Claude**, so run the skills under an account that may see it.
- Transcripts and `voices.json` (numbers computed from a voice, not audio) are kept beside the recordings. If that folder syncs to a cloud drive, they go there too.
- While a recap is in progress, `~/.local/share/meeting-plugin/cache/` holds the transcript text and a voice vector per line, for everyone who spoke. It is deleted when you save the recap or say you do not want it. If you just stop, it stays: finish the recap, or delete that folder.
- `/meeting:voices remove <name>` deletes every stored sample of that person. It does not touch that cache.

## When something looks wrong

| You see | Do |
|---|---|
| Invented sentences ("subscribe to our channel") in a transcript made by another tool | The run warns about known ones. Move that transcript away and run `/meeting:recap` again |
| One word or phrase over and over, in a transcript made with 0.1.0 | The model got stuck there, and what was said is missing. Move that transcript away and run `/meeting:recap` again |
| A word it always mishears | The recap lists new ones under **New glossary words**; agree when it asks to save. A `?` means it does not know the right spelling: tell it, or add the word to the glossary in the config note yourself |
| `ERROR no line of … starts with [mm:ss]` (`[h:mm:ss]` works too) | A transcript made by another tool in another format. Move it away and run again |
| `ERROR unreadable audio` | The file is still syncing, or cut off. Open it once in a player |
| `WARNING the graphics card could not be used` | The recording is still transcribed, by the small model. Close what is using the card (a game, another model) and it is used next time |
| `BUSY` | Another transcription is running |
| The run was interrupted | Run the same command again. Finished transcription is not repeated |
