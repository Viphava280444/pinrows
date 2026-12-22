<p align="center">
  <img src="docs/images/banner.svg" alt="pinrows: live info rows, pinned on top of your agents list" width="100%">
</p>

<p align="center">
  <a href="https://github.com/Viphava280444/pinrows/actions/workflows/tests.yml"><img src="https://github.com/Viphava280444/pinrows/actions/workflows/tests.yml/badge.svg?branch=main" alt="Tests"></a>
  <a href="https://github.com/Viphava280444/pinrows/releases/latest"><img src="https://img.shields.io/github/v/release/Viphava280444/pinrows?label=release&color=FFC81F&labelColor=000" alt="Newest release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-FFC81F?labelColor=000" alt="MIT license"></a>
</p>

Claude Code shows all your agents in one list: `claude agents`. But that list does not say how much of your weekly limit
is used, what your tokens cost, or whether your Mac can take one more agent. **pinrows** puts these answers on top of the
list, in rows that stay up to date.

![The claude agents screen. Six pinned rows show the weekly usage, the tokens of this week, all tokens, the working agents, a summary and the health of the Mac. The normal sessions are below them.](docs/images/list.png)

<sub>The real screen of Claude Code 2.1.354, with sample data.</sub>

- **It uses no tokens.** A row is a small script. No model runs behind it.
- **It needs no other packages.** pinrows is only Python and bash.
- **Your data stays on your computer.** [What it reads, writes and sends](#what-it-reads-writes-and-sends) is a short list.
- **Your own rows are easy.** Every command that prints text can be a row. `pinrows edit` opens the list of rows.

## Start

You need macOS, git, Python 3.9 or newer, and [Claude Code](https://code.claude.com/docs/en/overview) (tested with 2.1.354).

```sh
curl -fsSL https://raw.githubusercontent.com/Viphava280444/pinrows/main/install.sh | bash
pinrows up
claude agents
```

Now select each new row with the arrow keys and press `ctrl+t`. That pins the row on top. Claude Code has no command for a
pin, so you do this once by hand. `enter` opens the page of a row, and `ctrl+z` goes back to the list.

**After a restart of your computer,** run `pinrows up` again, and do it soon. Claude Code removes a row about five minutes
after its script ended, and then the pin is gone too. This line in your `~/.zshrc` does it each time that you type `agents`:

```sh
alias agents='pinrows up; claude agents'
```

[The install script](install.sh) is short, so you can read it first. It puts the newest release into `~/.pinrows` and a link
into `~/.local/bin`. If your terminal cannot find `pinrows` after that, the script has printed one line for your `~/.zshrc`.
Or do it by hand:

```sh
git clone https://github.com/Viphava280444/pinrows.git ~/.pinrows
mkdir -p ~/.local/bin && ln -s ~/.pinrows/bin/pinrows ~/.local/bin/
```

## The rows

| Row | What it tells you | New every |
|---|---|---|
| ⚡ WEEKLY USAGE | How much of your weekly plan limit is used, and when it starts again | 2 minutes |
| 💵 TOKENS THIS WEEK | Tokens in, tokens out, and their price on the API, for this plan week | 5 minutes |
| 📚 TOKENS IN TOTAL | The same for all days. It stays when Claude Code deletes old conversations | 15 minutes |
| 🤖 AGENTS WORKING NOW | How many sessions and subagents work now. The page shows their tasks | 2 minutes |
| 📋 SUMMARY | Who needs you, who is done, who works. The page shows questions and results | 1 minute |
| 💻 MAC HEALTH | The memory that your programs need, CPU, GPU, free disk | 1 minute |

🤖 and 📋 also change about 5 seconds after a background session starts, stops or waits for you. The number of ⚡ can be 15
minutes old, so the row shows the time of its reading.

Each row has a page behind it. These are the pages of 📋 SUMMARY and 💵 TOKENS THIS WEEK:

<p>
  <img src="docs/images/summary.png" alt="The summary page: one session needs input and shows its question, two are done and show their results, three work" width="49%" align="top">
  <img src="docs/images/tokens.png" alt="The page with the tokens of this week: by kind, by model and by day, with their price" width="49%" align="top">
</p>

## Your own rows

```sh
pinrows edit
```

This opens the list of rows in your editor. Save the list and close the editor. Then pinrows starts the new lines, removes
the deleted lines, and replaces the changed lines. If a line has a mistake, it says which one and changes nothing.

One line is one row: `seconds | name | command`. The last line that your command prints is the row, and the whole text is
its page. For example:

```
300 | 🔀 REVIEWS | ~/.pinrows/examples/pull-requests.sh
 60 | ✅ TODAY   | ~/.pinrows/examples/todo.sh ~/todo.md
120 | 🌍 WEBSITE | ~/.pinrows/examples/website.sh https://example.com
```

- To hide a row, put a `#` in front of its line.
- A new or changed row needs `ctrl+t` again, and it comes last. For the order of your list, run `pinrows down` and
  `pinrows up`, and pin all rows again.
- The command must end by itself, and it must not wait for a key. It starts again after the seconds of its line.
- Keep the last line short, with the important part first. In a window of 93 columns, about 28 columns are safe.
- The list drops color codes, but symbols keep their color. So the rows use 🟦, 🟨 and 🟥.

### A row to talk to

A page can only show things. For a talk about a page, start a normal session with a role, and pin it under the rows:

```sh
claude --bg --name "💬 TALK ABOUT TODAY" --append-system-prompt-file ~/.pinrows/examples/chat-role.md
```

It waits in the list and uses no tokens until your first message. [The role](examples/chat-role.md) is a short text file.
Write your own.

## The same look in your sessions

```sh
pinrows look on
```

This adds two things to all your Claude Code windows:

- **A status line** with the branch, the model, the cost, the context and your limits. If you have a status line already,
  yours stays.

  <img src="docs/images/statusline.png" alt="The status line: main, Opus 5.6, shop, $1.20, +128/-34, context 31%, then the 5-hour limit and the weekly limit with their reset times" width="640">

- **One banner with a sound when a turn ends.** It shows the name of the session and its result or its question, so this
  short text can also be on your locked screen. It is quiet while a subagent still works. For a background session, Claude
  Code sends its own banner while the list is open, and pinrows adds only the sound.

`pinrows look off` takes away exactly these entries. If nothing else changed since then, you get your old file back, byte for
byte. For the same colors, type `/theme` in Claude Code. I use
`dark-daltonized`, which is also good for people who cannot see red and green well.

## What it reads, writes and sends

**It reads:**

- the list from `claude agents --json`
- your conversations in `~/.claude/projects`: the token numbers, the title, the last question, and the names of subagent tasks
- the short texts of your sessions in `~/.claude/jobs`
- three things in `~/.claude.json`: the last usage answer, the name of your plan, and whether usage credits are on
- for MAC HEALTH, the list of running programs, and for the status line, the git branch

**It writes** only to `~/.claude/pinrows`, a folder that only you can open. The token history there holds numbers, model
names, and the names of your project folders and conversation files. It holds no text of a conversation. `look on` also edits
`~/.claude/settings.json`, and it first puts a copy of that file into the same folder.

**It sends nothing.** pinrows has no code for the network and no tracking. If the last usage answer is older than 15 minutes,
it runs the `/usage` command of Claude Code. Then Claude Code asks Anthropic for your limits, as it does when you type it.
Two of the examples use the network, because that is their job: `pull-requests.sh` and `website.sh`.

## Good to know

- **The dollars are not your bill.** They are the price of the same tokens on the Claude API. With a plan, you pay the plan.
- **An update of Claude Code can break a row.** Claude Code calls this screen a research preview, and some texts come from
  files that are not an official interface. Then the row says that it cannot read them, or that a number is too low or old.
  Each Monday, [a test](tests/live.py) starts and stops rows with the newest Claude Code. It cannot check the numbers,
  because that needs a real conversation.
- **Only this computer counts.** Your use on claude.ai or on another computer is only in the weekly limit.
- **Linux:** the unit tests run there too, but I use only macOS. The MAC HEALTH row needs macOS.
- **An API key has no weekly limit.** Then hide the row WEEKLY USAGE with `pinrows edit`.

## Update and remove

To update, run the install line again. Your rows keep their place and their pins. [The changelog](CHANGELOG.md) says what
is new.

To remove everything, also the token history:

```sh
pinrows down
pinrows look off
rm -rf ~/.pinrows ~/.claude/pinrows ~/.local/bin/pinrows
```

## Help

A bug or an idea? [Open an issue](https://github.com/Viphava280444/pinrows/issues/new/choose). I made pinrows for my own
work and I look after it in my free time, so an answer can take some days. [CONTRIBUTING.md](CONTRIBUTING.md) shows how to
change the code, and [SECURITY.md](SECURITY.md) how to report a security problem.

## License

[MIT](LICENSE). pinrows is an independent project. Anthropic did not make it and does not endorse it. Claude and Claude Code
are trademarks of Anthropic.
