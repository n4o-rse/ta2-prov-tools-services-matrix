#!/usr/bin/env python3
"""Identifiers for the matrix: the entry-ID pool and vocabulary placeholders.

Two different kinds of identifier are needed, and they are minted in two
different ways on purpose.

**Entry IDs** (``JREAD3``, ``RC5RQ2``, …) name the catalogue resources. They
become persistent w3id URIs the moment they are published, so they must never
be re-issued or re-computed from content: a corrected title would silently move
a resource to a new URI. They are therefore drawn *in order* from a fixed,
reproducibly generated pool. This module regenerates that pool with exactly the
parameters of ``n4o-rse/idgenerator`` (``PROV-RES-Matrix/identifier.py``), which
was verified to reproduce all 224 version-1 IDs at pool positions 0-223, in the
order the rows appear in the v1 matrix. Drawing the next unused position for a
new row therefore continues the existing series rather than starting a parallel
one.

**Vocabulary placeholders** name the type and context terms that do not yet have
an OCMDP identifier. These are not persistent commitments but stand-ins to be
replaced by CrossyBase Q-IDs once that vocabulary exists, so here a deterministic
hash of the term slug is exactly right: it is stable across runs and machines,
needs no registry, and re-deriving it never collides with a drawn entry ID
because placeholders are minted into the repository's own term namespace rather
than into the OCMDP one (see ``config/columns.yaml``).

Run standalone to inspect the pool::

    python py/n4o_identifiers.py --show 10
    python py/n4o_identifiers.py --placeholder terminologien
"""

from __future__ import annotations

import argparse
import hashlib
import random
import string
import sys

# --- pool parameters, verbatim from n4o-rse/idgenerator -------------------
# Changing any of these invalidates every ID ever issued. They are constants of
# the project, not tuning knobs.
CODE_LENGTH = 6
NUMBER_OF_CODES = 10_000
GENERATION_SEED = 20250729
SHUFFLE_SEED = 42
SALT_STRING = "SECRET_SALT"

FIRST_CHARACTERS = string.ascii_uppercase
OTHER_CHARACTERS = string.ascii_uppercase + string.digits

# Placeholder codes are marked so they can never be mistaken for a real OCMDP
# term: they carry their own prefix and live in the repository's namespace.
PLACEHOLDER_PREFIX = "X"


def hex_code(code: str, salt: str = SALT_STRING) -> str:
    """The verification hash the idgenerator stores next to each code."""
    return hashlib.sha256((salt + code).encode("utf-8")).hexdigest()


def verify_code(code: str, given_hex: str, salt: str = SALT_STRING) -> bool:
    return hex_code(code, salt) == given_hex


def build_pool(number_of_codes: int = NUMBER_OF_CODES) -> list[str]:
    """Regenerate the shuffled code pool.

    Same three steps as the idgenerator, in the same order: draw unique codes
    from a seeded RNG, sort them (which is what makes the set an ordered list
    independently of insertion order), then shuffle with a second seed. The
    result is a fixed sequence; position N is always the same code.
    """
    generator = random.Random(GENERATION_SEED)
    codes: set[str] = set()
    while len(codes) < number_of_codes:
        first = generator.choice(FIRST_CHARACTERS)
        rest = "".join(generator.choices(OTHER_CHARACTERS, k=CODE_LENGTH - 1))
        codes.add(first + rest)

    entries = [(code, hex_code(code)) for code in sorted(codes)]
    random.Random(SHUFFLE_SEED).shuffle(entries)
    return [code for code, _ in entries]


_POOL: list[str] | None = None
_INDEX: dict[str, int] | None = None


def pool() -> list[str]:
    """The pool, built once per process."""
    global _POOL, _INDEX
    if _POOL is None:
        _POOL = build_pool()
        _INDEX = {code: position for position, code in enumerate(_POOL)}
    return _POOL


def position_of(code: str) -> int | None:
    """Pool position of a code, or None if it was not drawn from the pool."""
    pool()
    return _INDEX.get(code)


def is_pool_id(code: str) -> bool:
    return position_of(code) is not None


def next_free(used: set[str], count: int = 1) -> list[str]:
    """The next ``count`` pool codes not already in ``used``.

    Positions are consumed strictly in order, so the sequence stays contiguous
    and a later run can tell where the previous one stopped without any state
    beyond the registry of IDs already in use.
    """
    drawn: list[str] = []
    for code in pool():
        if len(drawn) == count:
            break
        if code not in used:
            drawn.append(code)
    if len(drawn) < count:
        raise RuntimeError(
            f"pool exhausted: {count} codes requested, {len(drawn)} available; "
            f"raise NUMBER_OF_CODES (this extends the pool, it does not "
            f"renumber the existing one)")
    return drawn


def placeholder(slug: str) -> str:
    """A stable stand-in code for a vocabulary term with no OCMDP ID yet.

    Deterministic in the slug, in the alphabet of the real codes (leading
    letter, then letters and digits) but always starting with the placeholder
    prefix, so a glance at a graph tells you which terms are still provisional.
    """
    digest = hashlib.sha256(f"n4o-prov-matrix/{slug}".encode("utf-8")).digest()
    alphabet = OTHER_CHARACTERS
    tail = "".join(alphabet[byte % len(alphabet)]
                   for byte in digest[:CODE_LENGTH - 1])
    return PLACEHOLDER_PREFIX + tail


def is_placeholder(code: str) -> bool:
    return code.startswith(PLACEHOLDER_PREFIX) and not is_pool_id(code)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--show", type=int, metavar="N",
                        help="print the first N codes of the pool")
    parser.add_argument("--position", metavar="CODE",
                        help="print the pool position of a code")
    parser.add_argument("--placeholder", metavar="SLUG",
                        help="print the placeholder code for a term slug")
    args = parser.parse_args()

    if args.show:
        for index, code in enumerate(pool()[:args.show]):
            print(f"{index:>5}  {code}  {hex_code(code)}")
    if args.position:
        print(position_of(args.position.strip().upper()))
    if args.placeholder:
        print(placeholder(args.placeholder))
    if not any((args.show, args.position, args.placeholder)):
        codes = pool()
        print(f"pool of {len(codes)} codes, seeds "
              f"{GENERATION_SEED}/{SHUFFLE_SEED}, first: {codes[0]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
