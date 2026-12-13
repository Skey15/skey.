"""Voz en off con acento de España (Piper, offline) con pausas naturales.
Instalar:  pip install --break-system-packages piper-tts soundfile
Modelos (GitHub, ~70-80 MB, descomprimir con tar xjf):
  https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-es_ES-sharvard-medium.tar.bz2  (2 voces: --sid 0 / 1)
  https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-es_ES-davefx-medium.tar.bz2
Uso:  python3 voz_es.py guion.json salida.wav --modelo DIR [--sid 0] [--seed 7] [--escala 0.95] [--pausas 0.7] [--tomas 4 --asr DIR_WHISPER] [--grave 2]
  --tomas N + --asr: genera N tomas de cada frase y se queda con la que el reconocedor (whisper de sherpa-onnx) entiende mejor.
  --grave S: baja la voz S semitonos sin cambiar la velocidad (ffmpeg rubberband).
  --escala: duración de los fonemas (menos = más rápido; 0.95 ≈ ritmo de locutor de vídeo corto). --pausas: multiplica todas las pausas.
  guion.json = [ ["frase", "frase"], ["frase"], ... ]  -> una lista por escena; cada frase se dice como una oración.
  Las comas marcan pausas cortas de respiración (se alargan a 0,15-0,26 s); entre frases ~0,3 s; entre escenas ~0,45 s.
  Escribe "guasap" (WhatsApp), "iva" (IVA) y "tuercia punto com" para que lo pronuncie bien.
Salida: salida.wav (24 kHz) y salida.json = [[ini, fin, [[ini, fin] por frase]], ...] para sincronizar escenas y subtítulos.
"""
import sys, os, json, wave, io, random, re, difflib, subprocess, unicodedata, numpy as np, soundfile as sf
from piper import PiperVoice, SynthesisConfig
SR = 24000

def resample(a, sr):
    return a if sr == SR else np.interp(np.arange(0, len(a), sr / SR), np.arange(len(a)), a)

def trim(a, thr=.012):
    i = np.where(np.abs(a) > thr)[0]
    return a[max(0, i[0] - int(.02 * SR)): i[-1] + int(.06 * SR)] if len(i) else a

def stretch_commas(a, n, rnd, pm=1.0):
    """Alarga las n pausas internas más largas (las de las comas) hasta 0,15-0,26 s."""
    if n == 0: return a
    hop = int(.01 * SR); fr = np.array([np.sqrt(np.mean(a[i:i + 2 * hop] ** 2)) for i in range(0, len(a) - 2 * hop, hop)])
    thr = .06 * np.percentile(fr, 95); low = fr < thr; runs = []; i = 0
    while i < len(low):
        if low[i]:
            j = i
            while j < len(low) and low[j]: j += 1
            if i > 5 and j < len(low) - 5 and j - i >= 5: runs.append((j - i, i, j))
            i = j
        else: i += 1
    runs = sorted(sorted(runs, reverse=True)[:n], key=lambda r: r[1])
    out, last = [], 0
    for ln, i, j in runs:
        mid = (i + j) // 2 * hop; out.append(a[last:mid])
        extra = max(0, rnd.uniform(.15, .26) * pm - ln * hop / SR); out.append(np.zeros(int(extra * SR))); last = mid
    out.append(a[last:]); return np.concatenate(out)

def norm(t):
    t = unicodedata.normalize("NFD", t.lower()); t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = t.replace("guasap", "whatsapp").replace("tuercia punto com", "tuercia com")
    return re.sub(r"[^a-z0-9 ]", " ", t).split()

def asr_model(d):
    import sherpa_onnx
    return sherpa_onnx.OfflineRecognizer.from_whisper(encoder=f"{d}/base-encoder.int8.onnx", decoder=f"{d}/base-decoder.int8.onnx",
        tokens=f"{d}/base-tokens.txt", language="es", task="transcribe", num_threads=2)

def score(rec, x, frase):
    st = rec.create_stream(); st.accept_waveform(SR, x.astype(np.float32)); rec.decode_stream(st)
    return difflib.SequenceMatcher(None, norm(frase), norm(st.result.text)).ratio()

def main():
    g = json.load(open(sys.argv[1])); out = sys.argv[2]; a = sys.argv
    d = a[a.index("--modelo") + 1]; sid = int(a[a.index("--sid") + 1]) if "--sid" in a else None
    esc = float(a[a.index("--escala") + 1]) if "--escala" in a else 1.05
    pm = float(a[a.index("--pausas") + 1]) if "--pausas" in a else 1.0
    rnd = random.Random(int(a[a.index("--seed") + 1]) if "--seed" in a else 7)
    m = [f for f in os.listdir(d) if f.endswith(".onnx")][0]
    v = PiperVoice.load(f"{d}/{m}", config_path=f"{d}/{m}.json")
    if v.config.num_speakers <= 1: sid = None
    tomas = int(a[a.index("--tomas") + 1]) if "--tomas" in a else 1
    rec = asr_model(a[a.index("--asr") + 1]) if "--asr" in a and tomas > 1 else None
    parts, info, t = [np.zeros(int(.3 * SR))], [], .3
    for si, escena in enumerate(g):
        subs = []; s0 = t
        for fi, frase in enumerate(escena):
            best = None
            for _ in range(tomas):
                cfg = SynthesisConfig(speaker_id=sid, length_scale=rnd.uniform(esc - .03, esc + .03), noise_scale=rnd.uniform(.6, .75), noise_w_scale=rnd.uniform(.8, .95))
                buf = io.BytesIO()
                with wave.open(buf, "wb") as w: v.synthesize_wav(frase, w, syn_config=cfg)
                buf.seek(0); x, sr = sf.read(buf); x = trim(resample(x, sr))
                sc = score(rec, x, frase) if rec else 0
                if best is None or sc > best[0]: best = (sc, x)
            x = stretch_commas(best[1], frase.count(","), rnd, pm)
            subs.append([round(t, 2), round(t + len(x) / SR, 2)]); parts.append(x); t += len(x) / SR
            if fi < len(escena) - 1:
                p = rnd.uniform(.26, .34) * pm; parts.append(np.zeros(int(p * SR))); t += p
        info.append([round(s0, 2), round(t, 2), subs])
        if si < len(g) - 1:
            p = rnd.uniform(.4, .5) * pm; parts.append(np.zeros(int(p * SR))); t += p
    y = np.concatenate(parts); y = y / np.abs(y).max() * .9
    sf.write(out, y.astype(np.float32), SR)
    if "--grave" in a:
        st = float(a[a.index("--grave") + 1]); tmp = out + ".tmp.wav"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", out, "-af", f"rubberband=pitch={2 ** (-st / 12):.4f}:formant=preserved:pitchq=quality",
                        "-ar", str(SR), tmp], check=True); os.replace(tmp, out); json.dump(info, open(out.replace(".wav", ".json"), "w"))
    print("total", round(t, 2))

if __name__ == "__main__":
    main()
