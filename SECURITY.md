# Security

Please do not open a public issue for a security problem. Use the
[private form](https://github.com/Viphava280444/pinrows/security/advisories/new) of this repository. I answer as soon as I
can, and I fix the newest version.

## What matters most here

pinrows reads your Claude Code conversations and edits your `settings.json`. So these are serious problems:

- A text of a conversation, a key or a password lands in a file, a log or on the network. Or a banner shows more than the
  result or the question of a session.
- A text from a conversation runs as a command, or changes the terminal with control characters.
- `pinrows look on` or `off` damages `settings.json` or removes an entry that is not from pinrows.
- `pinrows up` or `down` stops or removes a session that pinrows did not start.

The commands in your own `rows.conf` run with your rights, like every script that you start. Read a row that you copy from
another person before you use it.
