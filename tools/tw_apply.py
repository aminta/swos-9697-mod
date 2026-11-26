"""4.3 data: write the real transfer windows (notes/data/transfer-windows-2627.json) into the pack.json of a world dir
(<dir>/<cc>/pack.json, key "transfer_windows": {"summer": {from, to}, "winter": {from, to}}, the schema tools/cal.py reads).
Dry run by default: python3 tools/tw_apply.py WORLD_DIR [--write]. Countries without data are left as they are (cal.py's default).
Careful: the country dirs of a world snapshot are often symlinks into another snapshot, so --write changes THAT one: copy with
cp -RL first when you only want to test."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), 'notes', 'data', 'transfer-windows-2627.json')


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    if not args:
        print(__doc__)
        return 2
    src, write = args[0], '--write' in argv
    data = json.load(open(DATA))
    n = skipped = 0
    for cc in sorted(os.listdir(src)):
        f = os.path.join(src, cc, 'pack.json')
        if not os.path.isfile(f):
            continue
        if cc not in data:
            skipped += 1
            print(f'{cc}: no data, default kept')
            continue
        pk = json.load(open(f))
        if pk.get('transfer_windows') == data[cc]:
            continue
        pk['transfer_windows'] = data[cc]
        n += 1
        if write:
            with open(f, 'w') as fh:             # the world dirs' own format: indent 1, ASCII escapes, no final newline
                fh.write(json.dumps(pk, indent=1))
    print(f'{n} packs {"written" if write else "would change (dry run)"}, {skipped} without data')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
