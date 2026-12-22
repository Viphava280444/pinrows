"""Dollars for one million tokens: input, output, cache read.

Source: https://platform.claude.com/docs/en/about-claude/pricing
A cache write costs 1.25 times the input price if it lasts 5 minutes, and 2 times if it lasts 1 hour.

A new model needs one new line. Put the newest model of a family first: a model that is not in the list
gets the price of the first one in its family, and the page says so.
"""
import re

PRICE_DAY = '21 Dec 2026'
PRICE = {
    'fable-5-2': (8, 40, .20), 'fable-5-1': (10, 50, .25), 'fable-5': (10, 50, 1),
    'mythos-5-2': (8, 40, .20), 'mythos-5-1': (10, 50, .25), 'mythos-5': (10, 50, 1),
    'opus-5-6': (4, 20, .20), 'opus-5-5': (4, 20, .20), 'opus-5': (5, 25, .50), 'opus-4-8': (5, 25, .50), 'opus-4-7': (5, 25, .50),
    'opus-4-6': (5, 25, .50), 'opus-4-5': (5, 25, .50), 'opus-4-1': (15, 75, 1.50), 'opus-4': (15, 75, 1.50),
    'sonnet-5-6': (2, 10, .10), 'sonnet-5-5': (2, 10, .10), 'sonnet-5': (2, 10, .20), 'sonnet-4-6': (3, 15, .30), 'sonnet-4-5': (3, 15, .30),
    'sonnet-4': (3, 15, .30),
    'haiku-5-5': (.10, .50, .01), 'haiku-4-5': (1, 5, .10),
}


def bare(model):
    """claude-haiku-4-5-20251001 -> haiku-4-5. It also reads the names of Bedrock and Vertex AI (us.anthropic.claude-opus-5-6-v1:0),
    the old order (claude-3-5-haiku), and the form claude-opus-4-0."""
    m = re.search(r'claude-([a-z]+)((?:-\d{1,2}(?!\d))*)', model)
    if m:
        return m[1] + re.sub('-0$', '', m[2])
    m = re.search(r'claude-(\d+(?:-\d{1,2}(?!\d))?)-([a-z]+)', model)
    return f'{m[2]}-{m[1]}' if m else model


def price(model):
    name = bare(model)
    return PRICE.get(name) or next((v for k, v in PRICE.items() if k.split('-')[0] == name.split('-')[0]), PRICE['fable-5-2'])


def model_name(model):
    """claude-opus-5-6 -> Opus 5.6"""
    family, _, version = bare(model).partition('-')
    return f'{family.capitalize()} {version.replace("-", ".")}'.strip()


def rate(model, prompt, speed):
    """How many times the normal price one request costs. Haiku 5.5 costs 5 times more for a prompt over 100,000 tokens.
    Fast mode costs 2 times more."""
    return 5 if bare(model) == 'haiku-5-5' and prompt > 100000 else 2 if speed == 'fast' else 1
