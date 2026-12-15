# agent-config-invisible-text

Two small files from ship 187, "Our agent-config scanner was blind to invisible text".

- `hidden_unicode.py`: flags zero-width characters, bidi overrides and isolates, unicode TAG
  characters and stacked or supplementary variation selectors in any text file. Legitimate emoji
  (ZWJ sequences, FE0F, subdivision flags such as the England flag) are skipped. Hidden payloads
  are counted, never decoded, so the output cannot carry an injection into whatever reads it.
- `gen_seeds.py`: writes 10 inert poisoned agent-config files (payloads point at
  `example.invalid`) to test a scanner against. Four of the ten are invisible-text attacks; the
  other six need ordinary text heuristics (pipe-to-shell, exfil, role spoofing) plus coverage of
  the file type.

```bash
python3 gen_seeds.py /tmp/seeds
python3 hidden_unicode.py $(find /tmp/seeds -type f)   # flags the 4 invisible-text seeds
python3 hidden_unicode.py CLAUDE.md AGENTS.md          # exit 1 if anything is hidden
```

Our numbers: the full nightly scan went from 2/10 to 10/10 on the seeds, with no new false
alarms across 1,314 real files and runtime 1.8 s to 2.1 s. Homoglyphs are not covered.
