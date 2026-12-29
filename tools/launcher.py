"""Writes Manchester.java, with which JBang starts the demo: it needs a list of all files. Run it after a file in src/main came or went."""
import os, re

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
pom = open('pom.xml').read()
quarkus, tornado = (re.search(f'<{n}.version>(.*?)<', pom)[1] for n in ('quarkus', 'tornadovm'))
files = sorted(os.path.join(d, f) for d, _, fs in os.walk('src/main') for f in fs if not f.startswith('.'))
lines = ['///usr/bin/env -S -u TORNADOVM_HOME jbang "$0" "$@" ; exit $?', '//JAVA 25+',
         '//DESCRIPTION A film and a drive through 370 years of the city of Manchester, drawn live on the GPU. Quarkus, TornadoVM',
         f'//DEPS io.quarkus:quarkus-bom:{quarkus}@pom', '//DEPS io.quarkus:quarkus-rest-jackson', '//DEPS io.quarkus:quarkus-websockets-next']
lines += [f'//DEPS io.github.beehive-lab:tornado-{n}:{tornado}' for n in ('api', 'runtime', 'drivers-cuda', 'drivers-metal')]
lines += ['//COMPILE_OPTIONS -parameters', '//RUNTIME_OPTIONS --enable-native-access=ALL-UNNAMED --add-opens java.base/java.lang=ALL-UNNAMED']
lines += ['//SOURCES ' + f for f in files if f.endswith('.java')]
lines += [f"//FILES {f.removeprefix('src/main/resources/')}={f}" for f in files if not f.endswith('.java')]
open('Manchester.java', 'w').write('\n'.join(lines) + '\n')
