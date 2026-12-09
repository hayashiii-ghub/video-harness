# 立ち絵を1枚に並べて清書させた絵を、身ぶりごとに切り分ける。別々に描かせると顔・色・大きさがずれるので、全部の身ぶりを
# 横に並べた1枚を Codex に清書させてから切り分ける（1枚ずつ描かせると、顔・色・大きさがずれる）。
# 全部を同じ倍率で縮め、身ぶりごとに今の絵（--ref）の髪のてっぺんと髪の真ん中に合わせて置く。
#   uv run -q --with pillow --with numpy --with scipy python -I common/split_sheet.py <並べた絵> <出力フォルダ> base p2 p3 glass \
#       --ref <今の絵のフォルダ> [--scale-from p3]
#   並べた絵は左から名前の順。--ref/<名前>/avatar-closed.png と同じ大きさのキャンバスに、<出力フォルダ>/<名前>/avatar-closed.png を書く。
#   倍率は --scale-from の身ぶりの髪の幅で決め、ほかも同じ倍率にする（清書の絵の中の大きさの比を保つ）。
import argparse
import os

import numpy as np
from PIL import Image
from scipy import ndimage

ap = argparse.ArgumentParser()
ap.add_argument('sheet'); ap.add_argument('out'); ap.add_argument('names', nargs='+')
ap.add_argument('--ref', required=True); ap.add_argument('--scale-from')
args = ap.parse_args()


def hair(a):
    """髪のかたまり（暗い所を細らせて、線や小物を消した物）の横の範囲とてっぺん"""
    d = ndimage.binary_erosion((a[..., 3] > 200) & (a[..., :3].max(-1) < 90), iterations=5)[: a.shape[0] * 3 // 4]
    ys, xs = np.nonzero(d)
    return xs.min(), xs.max(), ys.min()


sheet = Image.open(args.sheet).convert('RGBA')
cols = (np.asarray(sheet)[..., 3] > 128).any(0)
runs, s = [], None
for x, v in enumerate(list(cols) + [False]):
    if v and s is None:
        s = x
    if not v and s is not None:
        runs.append((s, x)); s = None
runs = [r for r in runs if r[1] - r[0] > 100]
if len(runs) != len(args.names):
    raise SystemExit(f'並んだ人数 {len(runs)} と名前の数 {len(args.names)} が違う')
crops = {n: sheet.crop((max(0, x0 - 10), 0, min(sheet.width, x1 + 10), sheet.height)) for (x0, x1), n in zip(runs, args.names)}
refs = {n: np.asarray(Image.open(f'{args.ref}/{n}/avatar-closed.png').convert('RGBA')).astype(int) for n in args.names}
key = args.scale_from or args.names[0]
rx0, rx1, _ = hair(refs[key]); cx0, cx1, _ = hair(np.asarray(crops[key]).astype(int))
k = (rx1 - rx0) / (cx1 - cx0)
for n in args.names:
    im = crops[n].resize((round(crops[n].width * k), round(crops[n].height * k)), Image.LANCZOS)
    rx0, rx1, rtop = hair(refs[n]); ix0, ix1, itop = hair(np.asarray(im).astype(int))
    h, w = refs[n].shape[:2]
    canvas = Image.new('RGBA', (w + 4000, h + 4000))
    canvas.alpha_composite(im, (2000 + round((rx0 + rx1 - ix0 - ix1) / 2), 2000 + rtop - itop))
    os.makedirs(f'{args.out}/{n}', exist_ok=True)
    canvas.crop((2000, 2000, 2000 + w, 2000 + h)).save(f'{args.out}/{n}/avatar-closed.png')
    print(n, '倍率', round(k, 3))
