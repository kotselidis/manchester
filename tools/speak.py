"""Writes down how the narrator pronounces her lines: tools/speech.txt. Then tools/Voice.java makes the sound.

Run both again after a change of a text in src/main/resources/META-INF/resources/story.json:
  uv venv -p 3.12 v && uv pip install -p v/bin/python 'misaki[en]' 'torch<2.9' pip && v/bin/python -m spacy download en_core_web_sm
  v/bin/python tools/speak.py && jbang tools/Voice.java
"""
import json, re
from pathlib import Path
from misaki import en

HERE = Path(__file__).parent
# names, in the alphabet of the speech network
NAMES = {'Harris': 'hˈæɹɪs', 'Mamucium': 'məmjˈukiəm', 'Irwell': 'ˈɜɹwɛl', 'Irk': 'ˈɜɹk', 'Medlock': 'mˈɛdlˌɑk', 'Chetham': 'ʧˈiTəm', 'Shudehill': 'ʃˈudhˌɪl', 'Peterloo': 'pˌiTəɹlˈu', 'Deansgate': 'dˈinzɡˌAt', 'Ancoats': 'ˈænkˌOts', 'Kersal': 'kˈɜɹzəl', 'Wyld': 'wˈIld', 'Rylands': 'ɹˈIləndz', 'Enriqueta': 'ˌɛnɹɪkˈɛTə', 'Pankhurst': 'pˈæŋkhɜɹst', 'Emmeline': 'ˈɛməlˌin', 'Christabel': 'kɹˈɪstəbˌɛl', 'Engels': 'ˈɛŋɡəlz', 'Beetham': 'bˈiTəm', 'Geim': 'ɡˈIm', 'Novoselov': 'nˌOvəsˈɛlˌɔf', 'Konstantin': 'kˈɑnstəntˌin', 'Buzzcocks': 'bˈʌzkˌɑks', 'Waterhouse': 'wˈɔTəɹhˌWs', 'Madox': 'mˈædəks', 'Marx': 'mˈɑɹks', 'Karl': 'kˈɑɹl', 'Humphrey': 'hˈʌmfɹi', 'Friedrich': 'fɹˈidɹɪk', 'Olivier': 'əlˈɪviˌA', 'Pantheon': 'pˈænθiˌɑn', 'IRA': 'ˌI ˌɑɹ ˈA', 'craftsmen': 'kɹˈæftsmən', 'Murray': 'mˈɜɹi', 'Andre': 'ˈɑndɹA', 'Laurence': 'lˈɔɹəns', 'Arkwright': 'ˈɑɹkɹˌIt', 'Haçienda': 'hˌɑsiˈɛndə', 'Newton Heath': 'nˈutᵊn hˈiθ', 'Gorton': 'ɡˈɔɹtᵊn', 'Trafford': 'tɹˈæfəɹd', 'Turing': 'tˈʊɹɪŋ', 'Rutherford': 'ɹˈʌðəɹfəɹd', 'Royce': 'ɹˈYs', 'Owens': 'ˈOənz', 'Munich': 'mjˈunɪk', 'Maine': 'mˈAn'}
ONES = 'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split()
TENS = 'x x twenty thirty forty fifty sixty seventy eighty ninety'.split()
DAYS = {'1st': 'first', '4th': 'fourth', '7th': 'seventh', '15th': 'fifteenth', '16th': 'sixteenth', '19th': 'nineteenth', '20th': 'twentieth', '21st': 'twenty-first'}
g2p = en.G2P(trf=False, british=False, fallback=None)


def two(n):
    return ONES[n] if n < 20 else TENS[n // 10] + ('-' + ONES[n % 10] if n % 10 else '')


def year(found):
    n = int(found[0])
    if 2000 <= n < 2010:
        return 'two thousand' + (' and ' + ONES[n % 100] if n % 100 else '')
    return two(n // 100) + (' hundred' if n % 100 == 0 else (' oh ' if n % 100 < 10 else ' ') + two(n % 100))


def sound(text):
    text = text.replace('St Peter', 'Saint Peter').replace('11:17', 'eleven seventeen').replace('201 metres', 'two hundred and one metres').replace('the year 79', 'the year seventy-nine')
    text = re.sub(r'\b\d+(st|th)\b', lambda m: DAYS[m[0]], text)
    text = re.sub(r'\b[12]\d{3}\b', year, text)
    for name, said in NAMES.items():
        text = re.sub(rf"\b{name}('s|s'|s)?\b", lambda m: f'[{m[0]}](/{said}{"z" if m[1] and not said.endswith(("z", "s")) else ""}/)', text)
    said, tokens = g2p(text)
    missing = [t.text for t in tokens if not t.phonemes and t.text.strip()]
    assert not missing and '❓' not in said, (text, missing)
    return said.strip()


out = []
for line in json.loads((HERE / '../src/main/resources/META-INF/resources/story.json').read_text()):
    said, breath = [], ''
    for sentence in re.split(r'(?<=[.!?]) ', line['text']):
        s = sound(sentence)
        if breath and len(breath) + len(s) > 190:
            said.append(breath)
            breath = ''
        breath = (breath + ' ' + s).strip()
    out.append(f"{line['id']}|{'¦'.join(said + [breath])}")
(HERE / 'speech.txt').write_text('\n'.join(out) + '\n')
print('\n'.join(out))
