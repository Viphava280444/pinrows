# Contributing

Thank you for your help. A small change can go straight into a pull request. For a bigger one, please
[open an issue](https://github.com/Viphava280444/pinrows/issues/new/choose) first, so we agree before you spend your time.

## Run it from your clone

```sh
git clone https://github.com/Viphava280444/pinrows.git
cd pinrows
bin/pinrows page summary                       # one page, now
python3 -m unittest discover -s tests -t .     # all tests, a few seconds
python3 tests/live.py                          # with the real Claude Code, about one minute
```

The tests use false folders, and `tests/live.py` uses its own list. So no test changes your sessions or your settings.

To try your own version by hand without your real list, give Claude Code another folder in one terminal window:

```sh
export CLAUDE_CONFIG_DIR=$(mktemp -d)
claude agents                                  # trust this folder, then press esc. The rows need no sign-in
bin/pinrows up && claude agents
bin/pinrows down                               # before you close the window
```

## Where things are

| File | What it does |
|---|---|
| `rows.conf` | The default rows |
| `pinrows/rows.py`, `pinrows/loop.sh` | Start and remove the rows, and print a page again and again |
| `pinrows/usage.py`, `tokens.py`, `sessions.py`, `mac.py` | The pages |
| `pinrows/prices.py` | The price list. A new model needs one new line |
| `pinrows/look.py` | The status line, the banner, and the change of `settings.json` |
| `docs/images/make.py` | Makes the screenshots again |
| `install.sh` | Installs and updates pinrows |

## What I look for

- **Only the Python standard library**, and Python 3.9. That is the version on a Mac, and nobody has to install something.
- **A row does not lie.** If a page cannot read something, it says so. It does not show an old number as a new one.
- **Simple English** in every text: short sentences, no hard words.
- **A test for each change.** A page is a function of its data, so a test gives it data and reads the text.
- **Official interfaces first.** If a page needs another file of Claude Code, it must also work without that file.

## A new release

1. Change `__version__` in `pinrows/__init__.py`, and add a part to `CHANGELOG.md`. A test checks that both agree.
2. When this is on `main`, push a tag: `git tag v0.2.0 && git push origin v0.2.0`

GitHub then runs all tests with that tag. If they pass, it makes the release with the text from the changelog. If a test
fails, delete the tag at once with `git push --delete origin v0.2.0`, because the install script takes the newest tag.

By taking part, you agree to the [code of conduct](CODE_OF_CONDUCT.md).
