"""Makes the background music: src/main/resources/META-INF/resources/music. It is written for this demo, note by note below, and all its instruments are computed here.
There is one file for each instrument. All are equally long and fit together, so the page can bring in or take away any of them while the music plays.
The end runs into the beginning: each file has half a second more on both sides, for a loop without a gap. Needs numpy, scipy and ffmpeg."""
import os, subprocess
import numpy as np
from scipy import signal

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../src/main/resources/META-INF/resources/music')
RATE, BEAT, BARS, EXTRA = 44100, 0.8, 32, 0.5
N = round(BARS * 4 * BEAT * RATE)
r = np.random.default_rng(1650)

# the bass note and the chord of each bar
D, A, Bm, Fm, G, Em, As = 'D4 F#4 A4', 'C#4 E4 A4', 'D4 F#4 B4', 'C#4 F#4 A4', 'D4 G4 B4', 'E4 G4 B4', 'D4 E4 A4'
CHORDS = [('D3', D), ('C#3', A), ('B2', Bm), ('F#2', Fm), ('G2', G), ('F#2', D), ('E2', 'D4 G4 B4'), ('A2', A),
          ('D3', D), ('C#3', A), ('B2', Bm), ('F#2', Fm), ('G2', G), ('F#2', D), ('G2', G), ('A2', As),
          ('B2', Bm), ('G2', G), ('D3', D), ('A2', A), ('B2', Bm), ('G2', G), ('E2', Em), ('A2', A),
          ('G2', G), ('A2', A), ('B2', Bm), ('F#2', D), ('G2', G), ('F#2', D), ('E2', 'D4 G4 B4'), ('A2', As)]
# the melody: in each bar, the beat where a note begins and the note
TUNE = ['0 F#5 3 E5', '0 E5 2 C#5', '0 D5 3 C#5', '0 A4', '0 B4 2 D5', '0 D5 2 A4', '0 G4 2 B4', '0 A4',
        '0 F#5 1.5 G5 2 A5', '0 E5 3 C#5', '0 D5 2 F#5', '0 C#5', '0 B4 1.5 C#5 2 D5', '0 F#5 3 E5', '0 D5 2 B4', '0 D5 2 E5',
        '0 F#5', '0 D5 2 B4', '0 A4 2 D5', '0 E5', '0 D5 2 F#5', '0 G5 3 F#5', '0 E5 2 B4', '0 C#5',
        '0 B4 1 D5 2 G5', '0 A5 3 E5', '0 F#5', '0 A4 2 D5', '0 G5 2 D5', '0 F#5', '0 E5 2 D5 3 B4', '0 D5 2 E5']


def hertz(note):
    step = {'C': 0, 'C#': 1, 'D': 2, 'D#': 3, 'E': 4, 'F': 5, 'F#': 6, 'G': 7, 'G#': 8, 'A': 9, 'A#': 10, 'B': 11}[note[:-1]]
    return 440 * 2 ** ((step - 9) / 12 + int(note[-1]) - 4)


def put(out, beat, sound, loud=1.0, side=0.0):
    """Adds a sound. What is longer than the piece goes on at its beginning. @param side from -1, left, to 1, right"""
    at = (round(beat * BEAT * RATE) + np.arange(len(sound))) % N
    for k, share in enumerate((np.cos((side + 1) * np.pi / 4), np.sin((side + 1) * np.pi / 4))):
        np.add.at(out[k], at, sound * loud * share)


def ends(sound, start, stop):
    """Lets a sound begin and end softly, in seconds."""
    a, b = max(1, int(start * RATE)), max(1, int(stop * RATE))
    sound[:a] *= np.sin(np.linspace(0, np.pi / 2, a)) ** 2
    sound[-b:] *= np.cos(np.linspace(0, np.pi / 2, b)) ** 2
    return sound


def bowed(f, seconds, bright):
    """Many violins or cellos: each a little out of tune, with its own vibrato."""
    t = np.arange(int(seconds * RATE)) / RATE
    out = np.zeros(len(t))
    for _ in range(6):
        wave = 2 * np.pi * f * 2 ** (r.normal(0, 5) / 1200) * t + 0.004 * f / 5.2 * np.sin(2 * np.pi * r.uniform(4.6, 5.6) * t + r.uniform(0, 6)) + r.uniform(0, 6)
        for k in range(1, 15):
            if k * f < 9000:
                out += np.sin(k * wave) / k * np.exp(-k * f / bright)
    return ends(out, 1.1, 1.6) / 6


def plucked(f, seconds, bright, dull):
    """A string that rings out: higher tones fade first."""
    t = np.arange(int(seconds * RATE)) / RATE
    out = np.zeros(len(t))
    for k in range(1, 22):
        g = k * f * np.sqrt(1 + 0.00012 * k * k)
        if g < 11000:
            out += np.sin(np.pi * k * 0.23) / k * np.exp(-k * f / bright) * np.sin(2 * np.pi * g * t) * np.exp(-t * (0.9 + dull * k))
    return ends(out, 0.002, 0.2)


def piano(f, seconds, force):
    t = np.arange(int(seconds * RATE)) / RATE
    out = np.zeros(len(t))
    for detune in (-0.4, 0.5):  # two strings for a tone
        for k in range(1, 16):
            g = k * f * 2 ** (detune / 1200) * np.sqrt(1 + 0.0004 * k * k)
            if g < 9000:
                slow = 0.35 + 0.16 * k + f / 1400
                out += force ** (0.35 * k) / k ** 1.1 * np.sin(2 * np.pi * g * t) * (0.65 * np.exp(-t * slow * 3) + 0.35 * np.exp(-t * slow))
    knock = signal.lfilter(*signal.butter(2, 900 / (RATE / 2)), r.normal(0, 1, len(t))) * np.exp(-t * 60) * 0.06
    return ends(out / 2 + knock, 0.004, 0.25)


def bell(f, seconds):
    t = np.arange(int(seconds * RATE)) / RATE
    out = sum(a * np.sin(2 * np.pi * f * m * t) * np.exp(-t * d) for m, a, d in ((1, 1, 1.1), (2.0, 0.35, 1.9), (3.01, 0.12, 3.4), (5.4, 0.05, 6)))
    return ends(out, 0.004, 0.3)


def hall(out, wet, seconds, dark=5200):
    """The echo of a large room, which also runs from the end into the beginning."""
    n = int(seconds * 1.6 * RATE)
    t = np.arange(n) / RATE
    for k in range(2):
        echo = r.normal(0, 1, n) * 10 ** (-3 * t / seconds) * np.minimum(1, t / 0.03)
        echo = signal.lfilter(*signal.butter(1, dark / (RATE / 2)), echo)
        echo = signal.lfilter(*signal.butter(1, 160 / (RATE / 2), 'high'), echo)
        echo /= np.sqrt((echo ** 2).sum())
        whole = np.zeros(N)
        whole[:n] = echo
        out[k] = out[k] * (1 - 0.4 * wet) + wet * np.fft.irfft(np.fft.rfft(out[k]) * np.fft.rfft(whole), N)
    return out


def strings():
    out = np.zeros((2, N))
    for bar, (_, chord) in enumerate(CHORDS):
        for i, note in enumerate(chord.split()):
            put(out, 4 * bar - 0.6, bowed(hertz(note), 4 * BEAT + 1.7, 1500), 0.5, (-0.6, 0.1, 0.6)[i])
    return hall(out, 0.8, 3.6)


def cellos():
    out = np.zeros((2, N))
    for bar, (bass, _) in enumerate(CHORDS):
        put(out, 4 * bar - 0.5, bowed(hertz(bass), 4 * BEAT + 1.6, 700), 0.8, 0.25)
        put(out, 4 * bar - 0.5, bowed(hertz(bass) * 2, 4 * BEAT + 1.6, 700), 0.25, -0.2)
    return hall(out, 0.5, 3.0)


def harp():
    out = np.zeros((2, N))
    for bar, (bass, chord) in enumerate(CHORDS):
        a, b, c = (hertz(n) for n in chord.split())
        low = hertz(bass)
        row = [low, a, b, c, 2 * a, c, b, a] if bar % 2 == 0 else [low, b, c, 2 * a, 2 * b, 2 * a, c, b]
        for i, f in enumerate(row):
            put(out, 4 * bar + i / 2 + r.normal(0, 0.012), plucked(f, 3.2, 2600, 0.55), (1.0 if i == 0 else 0.62) * r.uniform(0.85, 1.1), -0.35 + 0.1 * i)
    return hall(out, 0.45, 2.6)


def pianos():
    out = np.zeros((2, N))
    for bar, line in enumerate(TUNE):
        words = line.split()
        beats, notes = [float(b) for b in words[::2]], words[1::2]
        for b, note, end in zip(beats, notes, beats[1:] + [4.8]):
            put(out, 4 * bar + b + r.normal(0, 0.01), piano(hertz(note), (end - b) * BEAT + 1.6, 0.42), 0.9 if b == 0 else 0.72, 0.15)
        bass, chord = CHORDS[bar]
        put(out, 4 * bar, piano(hertz(bass), 4.2, 0.34), 0.55, -0.3)
        for i, note in enumerate(chord.split()):
            put(out, 4 * bar + 1 + i * 0.5, piano(hertz(note), 2.6, 0.22), 0.34, -0.15)
    return hall(out, 0.42, 3.0)


def mill():
    """The mills: short low strings, and a soft beat like a steam engine far away."""
    out = np.zeros((2, N))
    t = np.arange(int(0.5 * RATE)) / RATE
    beat = ends(np.sin(2 * np.pi * (46 * t + 34 * (1 - np.exp(-t * 28)) / 28)) * np.exp(-t * 9), 0.004, 0.1)
    for bar, (bass, chord) in enumerate(CHORDS):
        f, high = hertz(bass), hertz(chord.split()[0])
        for i in range(8):
            put(out, 4 * bar + i / 2, plucked(f if i % 4 != 3 else high, 0.9, 900, 1.7), (1.0, 0.45, 0.65, 0.5)[i % 4], 0.3)
        for b, loud in ((0, 0.9), (2, 0.6)):
            put(out, 4 * bar + b, beat, loud)
    return hall(out, 0.25, 1.6)


def glass():
    """The city of today: small bells in a quick pattern, over a deep tone."""
    out = np.zeros((2, N))
    for bar, (bass, chord) in enumerate(CHORDS):
        tones = [2 * hertz(n) for n in chord.split()]
        order = (0, 2, 1, 2) if bar % 2 == 0 else (1, 2, 0, 2)
        for i in range(16):
            swell = 0.55 + 0.45 * np.sin(np.pi * ((bar % 4) * 16 + i) / 64) ** 2
            put(out, 4 * bar + i / 4, bell(tones[order[i % 4]], 1.1), (0.5 if i % 4 else 0.8) * swell * 0.5, 0.75 * np.sin(i * 1.9))
        t = np.arange(int(4 * BEAT * RATE)) / RATE
        f = hertz(bass) / (2 if hertz(bass) > 100 else 1)
        put(out, 4 * bar, ends((np.sin(2 * np.pi * f * t) + 0.35 * np.sin(4 * np.pi * f * t)) * np.exp(-0.35 * t), 0.03, 0.35), 0.7)
    return hall(out, 0.4, 2.4)


def main():
    os.makedirs(OUT, exist_ok=True)
    mix = {'strings': -21, 'cellos': -24, 'harp': -23, 'piano': -20, 'mill': -24, 'glass': -25}  # how loud, in decibels
    for name, make in (('strings', strings), ('cellos', cellos), ('harp', harp), ('piano', pianos), ('mill', mill), ('glass', glass)):
        out = make()
        out -= out.mean(1, keepdims=True)
        out *= 10 ** (mix[name] / 20) / np.sqrt((out ** 2).mean())
        extra = round(EXTRA * RATE)
        whole = np.concatenate([out[:, -extra:], out, out[:, :extra]], 1).T
        print(name, 'highest', round(np.abs(whole).max(), 2), 'seam', round(np.abs(out[:, 0] - out[:, -1]).max(), 4))
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'f32le', '-ar', str(RATE), '-ac', '2', '-i', '-', '-c:a', 'libmp3lame', '-b:a', '112k', '-map_metadata', '-1', '-f', 'mp3', f'{OUT}/{name}.sound'],
                       input=np.clip(whole, -0.98, 0.98).astype('<f4').tobytes(), check=True)
    print('seconds', N / RATE)


if __name__ == '__main__':
    main()
