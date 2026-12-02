# PC-98 GM → FM patch tables: IBGM and GBGM

Two complete **GM → FM conversion tables** recovered from PC-98 sound drivers, published in a
JSON schema modelled on Sierra's SCI1 patch files (`patchMap` / `patchKeyShift` / `percMap` /
`velocityMap`), plus ready-to-use WOPN banks.

These are *not* hand-collected banks. They are the tables those drivers actually used when a game
fed them a General MIDI file — captured from the running driver, program by program.

> **2026-12-01 fix — operator order.** Both banks (and the `patches[].ops[]` in the JSONs) were
> previously assembled straight from the OPN register order (`0x30, 0x34, 0x38, 0x3C`), which is
> **OP1, OP3, OP2, OP4** — while WOPN slots are OP1, OP2, OP3, OP4. The middle two operators were
> therefore swapped, which wrecks any patch whose carriers sit on OP2/OP3 (algorithms 4-6:
> organs, strings, brass). All four banks were regenerated; every patch is now verified against the
> driver's own register writes (`tools/gbgm_check_banks.py`, 128/128 for both drivers).
> **If you downloaded a bank before this date, replace it.**

| | IBGM | GBGM |
|---|---|---|
| Author | Kuni & T.Ike ("Music Driver & MIDIemulator") | — (binary has no strings at all) |
| Target chip | **OPNA / YM2608** | **OPN / YM2203** (3 FM channels) |
| Games | 11 titles: Sunsoft *明星之梦*, KSS *Striders*, Nihon Plantec *Ryouki* / *Ryouki2*, T2 *nzkykg*, Janis *gtriangl*, Great *sinwaden*, … | Glodia *ZAVAS II -メヒテの大予言-* |
| Patch table | 128 programs; 5 builds share a byte-identical table, 2 builds have their own | 128 programs (111 unique) |
| Percussion (driver) | **RHY** (YM2608 hardware drums) on OPNA; SSG only as a fallback | **SSG only**, **15** drum keys captured |
| Percussion (bank) | borrowed FM kit, 32 keys | borrowed FM kit, 32 keys (same one) |
| Files | `ibgm.json`, `IBGM_GM.WOPN` | `gbgm.json`, `GBGM_GM.WOPN` |

Both drivers consume **General MIDI, SMF format 0** files. IBGM even prints
`[GMformat0file]` in its own banner.

## What is in each JSON

```
format            "pc98-gm-fm-table", version 1
source            driver name/size/vendor string, chip, games, exact capture method
patchMap[128]     GM program → index into patches[]      (identity here)
patchKeyShift     semitones added to incoming notes      (all 0)
patchVolumeAdjust dB adjustment on top of the patch      (all 0)
percMap[128]      MIDI note → patch index, -1 = not FM   (all -1: percussion is SSG)
velocityMapIndex  per-program index into velocityMap[]
velocityMap       velocity → attenuation; 127 = none
velocity_map_measured  false — see "Limitations"
patches[128]      the actual FM patch data
percussion_ssg    SSG drum register values - IBGM: 35/36/37/38/40; GBGM: 35-38, 40-50
```

Each `patches[i]` carries the raw register image and a decoded view:

```
alg, fb, lfosens        feedback / algorithm / LFO sensitivity (register 0xB0, 0xB4)
ops[4]                  operator 0..3 in register order 0x30 / 0x34 / 0x38 / 0x3C
                        each = dt, mul, tl, ks, ar, am, d1r, d2r, sl, rr, eg
raw                     the same 28 bytes as hex, exactly as written by the driver
tl_shift                TL offset applied to reach the louder bank (see below)
```

The operator encoding is the usual OPN/WOPN one —
`(DT<<4|MUL)`, `TL`, `(KS<<6|AR)`, `(AM<<7|D1R)`, `D2R`, `(SL<<4|RR)`, `SSG-EG`.

## Level: why `tl_shift` exists

Both drivers keep their carriers at a high TL — IBGM's carriers are *all* exactly `22`
(−16.5 dB), GBGM's sit around `23`. That is headroom the driver leaves for velocity scaling; raw,
the banks sound quiet.

Naively subtracting the same amount everywhere blows up on multi-carrier algorithms: several
carriers at full scale overdrive the chip's adder and the timbre turns harsh. The normalization
here instead computes, per patch, the **sum of carrier amplitudes**, targets 0.90 of full scale and
caps the boost at **+9 dB**, shifting all four operators equally so the modulation index (and
therefore the timbre) is unchanged. `tl_shift` is the resulting per-patch offset; add
`-tl_shift` to all four TLs to get the loud version, or leave the TLs alone for raw level.
TL is an attenuation clamped at 0, so an operator whose raw TL was below `tl_shift` ends up at 0
and the four operators are not shifted by an identical amount. That only affects already-quiet
operators and is left as-is rather than compressing the whole patch further.

`IBGM_GM.WOPN` / `GBGM_GM.WOPN` in this directory are the normalized banks.

## How the data was obtained

Not by static analysis — the table is what the driver *writes*, not what a byte pattern looks like.

1. The driver is run under an emulated DOS + PC-98 environment with a stub OPNA/MIDI port layer.
2. A synthetic SMF is fed to it: **128 program changes, one short note each**, so that every
   program produces exactly one patch-load.
3. Every write to the OPN/OPNA address/data ports is logged.
4. The log is split at key-on events; each segment is one program's register image.

For IBGM the driver is called through its music entry (`1010:3261`) with a fake interrupt frame.
For GBGM the driver installs an `INT 52h` API: `AH=3` resets, then `AX=0x0204` with `DS:SI`
pointing at the song bytes starts playback, and repeated `INT 08h` calls advance it.

GBGM has two quirks worth knowing if you reproduce this:

* it parses events from a **fixed offset `0x6B`** — the probe file must carry the same
  64-byte track-name meta event that the game's own files have;
* it needs the per-channel `B0 64 00 / B0 65 00 / E0 00 40` init events, otherwise it parses but
  never sounds.

Channel routing is fixed, not dynamic — but the split is **per MIDI channel**, and the two drivers
differ:

| driver | FM | SSG | percussion |
|---|---|---|---|
| **IBGM** (OPNA / 86 board) | **ch 0–5** (6 slots; reset to nothing on ch≥3 if the machine is not OPNA) | **ch 6–8** (ch6→`0x04/05`, ch7→`0x02/03`, ch8→`0x00/01`; on an OPNA machine ch8 is taken by the drum engine and never sounds) | **ch 9 → RHY**; SSG drum stream only when RHY is absent |
| **GBGM** (OPN) | **ch 0–2** (3 slots) | **ch 3–5** | **ch 9 → SSG drums** |

Putting notes on a channel that is not in the table produces exactly nothing — proof that there is
no voice stealing or free-slot search. (A 2026-12-01 full disassembly of IBGM confirmed this at the
code level: `0x338A` is `and al,0x0F / cmp al,6 / jae 0x33B4`, with no allocation loop anywhere;
see `drivers/ibgm/docs/IBGM-CODE.md`.)

## Limitations / honest caveats

* **Percussion is not FM.** IBGM on OPNA uses the chip's **RHY** (hardware drum section) - that is
  what the driver actually plays; SSG drums are only its fallback when RHY is not detected, and the
  `percussion_ssg` map shipped here is that fallback path. GBGM has no RHY path at all and uses SSG
  (keys 35-38, 40-50). `percMap` stays empty for both because neither uses FM patches for drums. **The WOPN banks still carry an FM drum kit** (borrowed
  from an existing OPN bank, identical in both files) so drums are audible when a bank is used
  standalone — that kit is not what these drivers actually played.
* **`velocityMap` is not measured.** We know both drivers apply velocity as a TL offset (they do not
  change the patch itself), but the exact curve has not been captured. The shipped map is flat
  (127 = no attenuation) and the flag `velocity_map_measured` is `false`. Treat it as "unknown",
  not as "identity".
  ↳ **Update 2026-12-01 (IBGM only)**: the curve *is* known now — carriers get
  `TL = max(0, 100 − (volume × velocity × 2) >> 8)` (volume = CC7, default 100); non-carriers keep
  the patch TL. See `drivers/ibgm/docs/IBGM-CODE.md` §5.3. The shipped `velocityMap` was **not**
  regenerated from it, so it still encodes "unknown".
* **Program 127 of GBGM is a default patch**, not a real instrument: the driver returns its
  "no program change received" state (alg 0, TL 115) for 127. Kept as-is for fidelity.
* **Only the melodic layer** is covered. SSG voice allocation, portamento and the drivers' own
  quirks in edge cases are out of scope.
* IBGM's 128-entry table was verified byte-identical across 5 builds; `nzkykg` and `gtriangl`
  ship their own tables (677 / 1464 differing fields out of 3200) and are not included here.
* The two tables are **unrelated to each other**. Despite both ending in "BGM", patch-level
  similarity between IBGM and GBGM sits at the noise floor of two independently written OPN banks
  (0 identical patches; same-program envelope match 3.9/16). They are separate designs.

## Using it

* **OPN2 Bank Editor** (Wohlstand) opens `*.WOPN` directly — all 128 slots are labelled with GM names.
  Note: both files declare **one melodic + one percussion bank**. A `percussion bank count = 0` header
  makes OPN2BE reject the file with "bad file format", so the percussion bank is always present.
* **libOPNMIDI / any WOPN consumer**: load the bank, map GM programs 1:1 to slots.
* **Rebuilding a bank from JSON**: the `raw` field per patch is exactly the 28 operator bytes; pack
  it after the 37-byte instrument header (name, note offset, velocity offset, percussion key,
  lfo sens) plus `delay_on`/`delay_off` = 1 to satisfy WOPN v2's "blank instrument" rule.

## Reproducing

| step | file |
|---|---|
| IBGM calibration (probe → register log) | `tools/ibgm_cal.py` |
| IBGM log → WOPN | `drivers/ibgm/tables/cal_to_wopn.py` |
| GBGM harness (install, play, tick) | `tools/gbgm_cal.py` |
| GBGM log → WOPN | `drivers/gbgm/tables/gbgm_to_wopn.py` |
| this JSON | `tools/make_community_pack.py` |

A pre-release check lives in `tools/verify_community_pack.py`: it re-runs the generator and
asserts the JSON comes out byte-identical, then compares every `patches[].raw` against the WOPN
operator bytes (raw bank exact; normalized bank differing only by `tl_shift`, with TL clamped at 0).

The per-driver reverse-engineering notes (interface, disassembly, dead ends) are in
`drivers/ibgm/docs/IBGM.md` and `drivers/gbgm/docs/GBGM.md`.

## Legal

No driver binaries and no game data are included — only **register values captured by observation**,
plus the derived bank files. The tables originate from commercial PC-98 software; this is published
for research, preservation and interoperability. If a rights holder objects, the data will be
withdrawn.
