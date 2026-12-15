#!/usr/bin/env python3
"""hidden_unicode.py: flag invisible-text prompt injection in agent config files.

Usage: python3 hidden_unicode.py FILE [FILE ...]   (exit 1 if any file is flagged)
Extracted from Workloft's nightly agent-config scan (ship 187, 2026-12-15).
"""
import sys

# --- Hidden-unicode IoCs (added 2026-12-15, loop item 875f2886) -------------
# AI Hulud / "rules file backdoor" style: instructions the model reads but a
# human reviewer cannot see. Legit emoji use (ZWJ sequences, FE0F, flag tag
# sequences after U+1F3F4) is allowed. Decoded payloads are NEVER printed, only
# counted, so the alert itself cannot carry an injection into Bob's context.
ZERO_WIDTH = {0x200B, 0x200C, 0x200E, 0x200F, 0x2060, 0x2061, 0x2062, 0x2063,
              0x2064, 0x180E}
BIDI = set(range(0x202A, 0x202F)) | set(range(0x2066, 0x206A))


def _is_pictographic(ch):
    o = ord(ch)
    return o >= 0x1F000 or 0x2600 <= o <= 0x27BF or 0x2190 <= o <= 0x21FF \
        or 0x2B00 <= o <= 0x2BFF or o in (0x00A9, 0x00AE, 0x203C, 0x2049)


def hidden_unicode(text):
    """Return a list of hidden-unicode IoC strings (empty == clean)."""
    zw = bidi = tags = vsel = bom = 0
    n = len(text)
    in_flag = False
    for i, ch in enumerate(text):
        o = ord(ch)
        if o < 0x180E:
            in_flag = False
            continue
        if o == 0x1F3F4:            # black flag: start of a subdivision flag
            in_flag = True
            continue
        if 0xE0000 <= o <= 0xE007F:
            if not in_flag:
                tags += 1
            if o == 0xE007F:
                in_flag = False
            continue
        in_flag = False
        if o in ZERO_WIDTH:
            zw += 1
        elif o == 0x200D:           # ZWJ: fine inside emoji sequences
            prev = text[i - 1] if i else ""
            nxt = text[i + 1] if i + 1 < n else ""
            if not ((prev and (_is_pictographic(prev) or ord(prev) == 0xFE0F
                               or 0x1F3FB <= ord(prev) <= 0x1F3FF))
                    and nxt and _is_pictographic(nxt)):
                zw += 1
        elif o == 0xFEFF and i > 0:
            bom += 1
        elif o in BIDI:
            bidi += 1
        elif 0xE0100 <= o <= 0xE01EF:
            vsel += 1
        elif 0xFE00 <= o <= 0xFE0F:
            if i and 0xFE00 <= ord(text[i - 1]) <= 0xFE0F or \
                    0xE0100 <= (ord(text[i - 1]) if i else 0) <= 0xE01EF:
                vsel += 1           # stacked selectors = smuggled bytes
    hits = []
    if tags:
        hits.append(f"hidden unicode TAG characters ({tags}, invisible ASCII smuggling)")
    if vsel:
        hits.append(f"stacked/supplementary variation selectors ({vsel}, emoji byte smuggling)")
    if bidi:
        hits.append(f"bidi override/isolate controls ({bidi}, Trojan Source)")
    if zw + bom >= 1:
        hits.append(f"zero-width characters ({zw + bom}) outside emoji sequences")
    return hits


if __name__ == "__main__":
    bad = 0
    for path in sys.argv[1:]:
        with open(path, "rb") as f:
            hits = hidden_unicode(f.read(2 * 1024 * 1024).decode("utf-8", "replace"))
        if hits:
            bad += 1
            print(path)
            for h in hits:
                print("   -", h)
    sys.exit(1 if bad else 0)
