# SPDX-License-Identifier: MIT
"""What test-firmware plays: "Drunken Sailor" (traditional), its melody with a bass and off-beat chords."""

# melody in eighths, D dorian; four lines a part: verse, then chorus
A, B, D, E, F, G, HC, HD, LC = 69, 71, 62, 64, 65, 67, 72, 74, 60
RUN = [(A, 1), (A, .5), (A, .5), (A, 1), (A, .5), (A, .5)]
LOW = [(G, 1), (G, .5), (G, .5), (G, 1), (G, .5), (G, .5)]
END = [(A, 1), (B, 1), (HC, 1), (HD, 1), (HC, 1), (A, 1), (G, 1), (E, 1), (D, 2), (D, 2)]
VERSE = RUN + [(A, 1), (D, 1), (F, 1), (A, 1)] + LOW + [(G, 1), (LC, 1), (E, 1), (G, 1)] + RUN + END
CHORUS = [(A, 3), (A, 1), (A, 1), (D, 1), (F, 1), (A, 1), (G, 3), (G, 1), (G, 1), (LC, 1), (E, 1), (G, 1), (A, 3), (A, 1)] + END
DM, CM = (38, (50, 53, 57)), (36, (48, 52, 55))
CHORDS = [DM, DM, CM, CM, DM, DM, CM, DM]          # one per four eighths
EIGHTH = 0.23


def events():
    """[(seconds, message)] of one verse and chorus, in order; and its length in seconds"""
    out, t = [], 0.0

    def note(at, n, length, velocity):
        out.append((at * EIGHTH, 1, bytes([0x90, n, velocity])))
        out.append(((at + length * 0.85) * EIGHTH, 0, bytes([0x80, n, 0])))
    for part in (VERSE, CHORUS):
        at = t
        for n, length in part:
            note(at, n, length, 100 if at % 2 == 0 else 88)
            at += length
        for i, (bass, chord) in enumerate(CHORDS):
            for beat in (0, 2):
                note(t + 4 * i + beat, bass, 1, 80)
                for n in chord:
                    note(t + 4 * i + beat + 1, n, 0.6, 50)
        t = at
    return [(s, m) for s, _, m in sorted(out)], t * EIGHTH


def play(send, seconds, clock, sleep):
    """whole rounds until the time is up; the number of notes"""
    todo, length = events()
    t0, rounds, notes = clock(), 0, 0
    while rounds == 0 or (rounds + 0.5) * length < seconds:
        for at, m in todo:
            left = t0 + rounds * length + at - clock()
            if left > 0:
                sleep(left)
            send(m)
            notes += m[0] == 0x90
        rounds += 1
    return notes
