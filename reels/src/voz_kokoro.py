"""Voz en off más natural (Kokoro, offline) con fonética de España (θ en c/z) y pausas de respiración.
Instalar:  pip install --break-system-packages kokoro-onnx soundfile
Modelos:   kokoro-v1.0.onnx y voices-v1.0.bin (releases de thewh1teagle/kokoro-onnx) en --modelos DIR
Uso:  python3 voz_kokoro.py guion.json salida.wav --modelos DIR [--voz ef_dora] [--velocidad 1.0] [--seed 7]
  guion.json = [ ["frase", ...], ... ] (una lista por escena). Escribe "guasap", "iva", "tuercia punto com".
Salida: salida.wav y salida.json = [[ini, fin, [[ini, fin] por frase]], ...]
"""
import sys, json, random, numpy as np, soundfile as sf
from kokoro_onnx import Kokoro
SR = 24000

def trim(a, thr=.01):
    i = np.where(np.abs(a) > thr)[0]
    return a[max(0, i[0] - int(.02 * SR)): i[-1] + int(.08 * SR)] if len(i) else a

def main():
    a = sys.argv; g = json.load(open(a[1])); out = a[2]
    d = a[a.index("--modelos") + 1]; voz = a[a.index("--voz") + 1] if "--voz" in a else "ef_dora"
    vel = float(a[a.index("--velocidad") + 1]) if "--velocidad" in a else 1.0
    rnd = random.Random(int(a[a.index("--seed") + 1]) if "--seed" in a else 7)
    k = Kokoro(f"{d}/kokoro.onnx", f"{d}/voices.bin")
    parts, info, t = [np.zeros(int(.3 * SR))], [], .3
    for si, escena in enumerate(g):
        subs = []; s0 = t
        for fi, frase in enumerate(escena):
            x, _ = k.create(frase, voice=voz, speed=vel * rnd.uniform(.97, 1.03), lang="es",
                            clause_pause=rnd.uniform(.14, .2), sentence_pause=.25)
            x = trim(x)
            subs.append([round(t, 2), round(t + len(x) / SR, 2)]); parts.append(x); t += len(x) / SR
            if fi < len(escena) - 1:
                p = rnd.uniform(.2, .26); parts.append(np.zeros(int(p * SR))); t += p
        info.append([round(s0, 2), round(t, 2), subs])
        if si < len(g) - 1:
            p = rnd.uniform(.3, .36); parts.append(np.zeros(int(p * SR))); t += p
    y = np.concatenate(parts); y = y / np.abs(y).max() * .9
    sf.write(out, y.astype(np.float32), SR); json.dump(info, open(out.replace(".wav", ".json"), "w"))
    print("total", round(t, 2))

if __name__ == "__main__":
    main()
