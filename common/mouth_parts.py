# 立ち絵の口を3段（閉じ・半開き・開き）にする。口は顔と別の部品にして、口の線を消した顔の上に置く。
# Codex に「口だけ開いた絵」を描かせると、大きさも口以外の所もずれるので、絵ごとは重ねられない。
# 生成した絵からは口（赤茶の中と黒いふち）だけを切り出す。3つとも同じ倍率・同じ中心に置くので、口以外の画素は閉じた絵のまま（ちらつかない）。
#   uv run -q --with pillow --with numpy --with scipy python -I common/mouth_parts.py <閉じた絵> <半開きの生成> <開きの生成> <出力フォルダ> \
#       --box x0,y0,x1,y1 --gbox x0,y0,x1,y1 [--scale 0.75] [--tilt] [--dy 0]
#   --box は閉じた絵の口のまわり、--gbox は生成した絵の口のまわり（ひげ・ほくろを拾わない広さにする）。
#   --scale は口の幅 ÷ 元の閉じた線の幅（例：0.75）。--tilt は半開き・開きを閉じた線と同じだけ傾ける（斜めの顔向け）。
#   出力は <出力フォルダ>/avatar-{closed,half,open}.png
import argparse
import os

import numpy as np
from PIL import Image
from scipy import ndimage

ap = argparse.ArgumentParser()
ap.add_argument('closed'); ap.add_argument('half'); ap.add_argument('open'); ap.add_argument('out')
ap.add_argument('--box', required=True); ap.add_argument('--gbox', required=True)
ap.add_argument('--scale', type=float, default=0.75); ap.add_argument('--tilt', action='store_true'); ap.add_argument('--dy', type=int, default=0)
args = ap.parse_args()
box = [int(v) for v in args.box.split(',')]
gbox = [int(v) for v in args.gbox.split(',')]


def biggest(mask):
    lab, n = ndimage.label(mask)
    if n == 0:
        raise SystemExit('口が見つからない（範囲を見直す）')
    return lab == (np.argmax(ndimage.sum(mask, lab, range(1, n + 1))) + 1)


c = np.asarray(Image.open(args.closed).convert('RGBA')).astype(float)
x0, y0, x1, y1 = box
sub = c[y0:y1, x0:x1]
line = biggest((sub[..., 3] > 200) & (sub[..., :3].max(-1) < 80))
ys, xs = np.nonzero(line)
cx, cy = x0 + xs.mean(), y0 + ys.mean()
lw = xs.max() - xs.min() + 1
# 顔：線と、そのまわり 2px を、すぐ外の肌の色（中央値）で塗る
erase = ndimage.binary_dilation(line, iterations=2)
ring = ndimage.binary_dilation(erase, iterations=4) & ~erase
face = c.copy()
face[y0:y1, x0:x1][erase, :3] = np.median(sub[ring & (sub[..., :3].min(-1) > 120)][:, :3], axis=0)
cov = np.cov(np.vstack([xs - xs.mean(), ys - ys.mean()]))
ang = (np.degrees(np.arctan2(*np.linalg.eigh(cov)[1][:, -1][::-1])) + 90) % 180 - 90
os.makedirs(args.out, exist_ok=True)


def put(sprite, k, state, rot=0.0):
    im = Image.fromarray(sprite.astype(np.uint8), 'RGBA')
    im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    if rot:
        im = im.rotate(-rot, resample=Image.BICUBIC, expand=True)
    out = Image.fromarray(face.astype(np.uint8), 'RGBA')
    out.alpha_composite(im, (round(cx - im.width / 2), round(cy + args.dy - im.height / 2)))
    out.save(f'{args.out}/avatar-{state}.png')
    print(state, '線の幅', lw, '傾き', round(float(ang), 1), '口', im.size)


lm = ndimage.binary_dilation(line, iterations=1)
lys, lxs = np.nonzero(lm)
ls = sub[lys.min():lys.max() + 1, lxs.min():lxs.max() + 1].copy()
ls[..., 3] = np.where(lm[lys.min():lys.max() + 1, lxs.min():lxs.max() + 1], 255, 0)
put(ls, args.scale, 'closed')
for state, path in (('half', args.half), ('open', args.open)):
    g = np.asarray(Image.open(path).convert('RGBA')).astype(float)
    gx0, gy0, gx1, gy1 = gbox
    gs = g[gy0:gy1, gx0:gx1]
    r, gg, b = gs[..., 0], gs[..., 1], gs[..., 2]
    inner = biggest((gs[..., 3] > 200) & (r - gg > 35) & (r < 200) & (b < 110))
    m = ndimage.binary_fill_holes(inner | (ndimage.binary_dilation(inner, iterations=6) & (gs[..., :3].max(-1) < 90)))  # 黒いふちまで含める
    ys2, xs2 = np.nonzero(m)
    bx0, bx1, by0, by1 = xs2.min(), xs2.max() + 1, ys2.min(), ys2.max() + 1
    sprite = gs[by0:by1, bx0:bx1].copy()
    sprite[..., 3] = np.where(m[by0:by1, bx0:bx1], 255, 0)
    put(sprite, args.scale * lw / (bx1 - bx0), state, ang if args.tilt else 0.0)
