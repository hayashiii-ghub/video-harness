# 台本の全文を1回で読ませるための whole/ を作る（場面ごとに作るより声の調子が飛ばず、声の上限も1本1回で済む）。
#   python3 -I whole.py → whole/script.json（読み上げ文を改行でつないだ1場面 all）と whole/tts.mjs
# 続けて whole/ で node tts.mjs all を走らせ、audio/all.wav を audio/takes/all-<何本目>.wav に写してから split.py で切る（本を足すときも同じ）。
import json
import os
import shutil

s = json.load(open('script.json', encoding='utf-8'))
os.makedirs('whole/audio/takes', exist_ok=True)
shutil.copy2('tts.mjs', 'whole/tts.mjs')
w = {k: s[k] for k in ('voice', 'model', 'style')}
w['scenes'] = [{'id': 'all', 'tts': '\n'.join(sc['tts'] for sc in s['scenes']), 'telop': []}]
json.dump(w, open('whole/script.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
print(len(w['scenes'][0]['tts']), '字')
