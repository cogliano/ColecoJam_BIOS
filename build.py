#!/usr/bin/env python3
"""Build the ColecoJam BIOS.

    python3 build.py                      # original ColecoJam font
    python3 build.py --font-from my_bios.bin   # glyphs captured from your own BIOS dump
    python3 build.py --test               # build, then run the test suite

Output: build/colecojam.bin (exactly 8192 bytes), .lst listing, .sym symbols.
Needs only Python 3.  The test suite also needs:  pip install z80 pillow
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))


def run(*args):
    print('>', ' '.join(args))
    subprocess.check_call([sys.executable] + list(args), cwd=ROOT)


def main():
    args = sys.argv[1:]
    os.makedirs(os.path.join(ROOT, 'build'), exist_ok=True)
    if '--font-from' in args:
        rom = args[args.index('--font-from') + 1]
        run('tools/import_font.py', rom, 'src/font.inc')
    elif not os.path.exists(os.path.join(ROOT, 'src', 'font.inc')):
        run('tools/gen_font.py')
    run('tools/zasm.py', 'src/bios.asm', 'build/colecojam.bin',
        '--size', '0x2000', '--sym', 'build/colecojam.sym')
    if '--test' in args:
        run('tests/test_zasm.py', 'tools')
        run('tests/run_tests.py')


if __name__ == '__main__':
    main()
