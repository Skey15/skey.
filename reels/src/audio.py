"""Voz en off (Kokoro, offline) + música propia de fondo, y mezcla con el vídeo.
Instalar: pip install --break-system-packages kokoro-onnx soundfile
Modelos (GitHub): https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx y voices-v1.0.bin
Uso:
  python3 audio.py voz guion.json salida.wav [--voz em_alex|ef_dora] [--modelos DIR]
      guion.json = ["frase 1", "frase 2", ...]  (escribe "guasap" en vez de WhatsApp para la pronunciación)
      imprime los tiempos [inicio, fin] de cada frase para sincronizar subtítulos y escenas
  python3 audio.py mezcla voz.wav video_mudo.mp4 final.mp4
"""
import sys, json, subprocess, numpy as np, soundfile as sf
SR = 24000

def voz(guion, out, v="em_alex", d="."):
    from kokoro_onnx import Kokoro
    k = Kokoro(f"{d}/kokoro.onnx", f"{d}/voices.bin")
    parts, info, t = [np.zeros(int(.35 * SR))], [], .35
    for s in json.load(open(guion)):
        a, _ = k.create(s, voice=v, speed=1.12, lang="es")
        info.append([round(t, 2), round(t + len(a) / SR, 2)]); parts.append(a); t += len(a) / SR
        parts.append(np.zeros(int(.22 * SR))); t += .22
    sf.write(out, np.concatenate(parts), SR); print(json.dumps(info)); print("total", round(t, 2))

def musica(D):
    n = int(D * SR); t = np.arange(n) / SR; note = lambda m: 440 * 2 ** ((m - 69) / 12)
    chords = [[57, 60, 64], [53, 57, 60], [48, 52, 55], [55, 59, 62]]; pad = np.zeros(n); L = 2.4
    for i in range(int(D / L) + 1):
        s = int(i * L * SR); e = min(n, int((i + 1) * L * SR) + int(.4 * SR))
        if s >= n: break
        tt = np.arange(e - s) / SR; env = np.minimum(1, tt / .5) * np.minimum(1, np.maximum(0, (L + .4 - tt) / .6))
        for m in chords[i % 4]:
            f = note(m); pad[s:e] += env * (np.sin(2 * np.pi * f * tt) + .3 * np.sin(4 * np.pi * f * tt)) / 3
        pad[s:e] += env * .6 * np.sin(2 * np.pi * note(chords[i % 4][0] - 12) * tt)
    k = np.zeros(n)
    for b in np.arange(0, D, .6):
        s = int(b * SR); m = min(n, s + int(.25 * SR)); tt = np.arange(m - s) / SR
        k[s:m] += np.sin(2 * np.pi * (55 + 60 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 14)
    mus = pad * .5 + k * .5; mus /= np.abs(mus).max()
    return mus * np.minimum(1, t / 1.0) * np.minimum(1, (D - t) / 1.5)

def fx(vozwav):
    """Voz más natural: limpia graves, da presencia, compresión suave y un poco de sala."""
    o = vozwav.replace(".wav", "_fx.wav")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", vozwav, "-af",
                    "highpass=f=75,equalizer=f=220:t=q:w=1:g=1.5,equalizer=f=3200:t=q:w=1.2:g=2.5,"
                    "acompressor=threshold=-18dB:ratio=2.5:attack=8:release=120,aecho=0.9:0.6:18|32:0.06|0.04",
                    "-ar", str(SR), o], check=True)
    return o

def mezcla(vozwav, video, out):
    vozwav = fx(vozwav)
    D = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video]))
    n = int(D * SR); vo, _ = sf.read(vozwav); vo = np.pad(vo, (0, max(0, n - len(vo))))[:n]; vo = vo / np.abs(vo).max() * .9
    env = np.convolve(np.abs(vo) > .02, np.ones(int(.3 * SR)) / int(.3 * SR), "same")
    mix = vo + musica(D) * (.16 - .10 * np.clip(env * 3, 0, 1)); mix /= max(1, np.abs(mix).max() / .95)
    sf.write(out + ".wav", mix.astype(np.float32), SR)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", video, "-i", out + ".wav", "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                    "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-shortest",
                    "-movflags", "+faststart", out], check=True)
    print("ok", out)

if __name__ == "__main__":
    a = sys.argv
    if a[1] == "voz":
        v = a[a.index("--voz") + 1] if "--voz" in a else "em_alex"; d = a[a.index("--modelos") + 1] if "--modelos" in a else "."
        voz(a[2], a[3], v, d)
    else:
        mezcla(a[2], a[3], a[4])
