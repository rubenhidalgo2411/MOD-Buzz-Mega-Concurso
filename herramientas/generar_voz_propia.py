# -*- coding: utf-8 -*-
"""
Genera con TU VOZ CLONADA (la de tu app.py) las preguntas nuevas del Buzz! y las deja
en el formato del juego (.vgp). Se puede parar con Ctrl+C y volver a lanzar: continua donde lo dejo.

Uso (desde la carpeta donde esta app.py, con el mismo Python con el que lo ejecutas):
    python generar_voz_propia.py --probar          <- genera 6 pruebas para oirlas antes
    python generar_voz_propia.py                   <- genera todas las que falten
    python generar_voz_propia.py --voz "MiVoz"     <- si no, te deja elegir de la lista
Resultado:  salidas_preguntas\\vgp\\*.vgp   (para el juego)   y   salidas_preguntas\\wav\\*.wav   (para escucharlas)

v2: cada trozo se COMPRUEBA con Whisper (un reconocedor de voz): si a tu voz clonada se le "come" la primera
palabra (fallo conocido de XTTS) o dice otra cosa, se repite con otra variante hasta que sale bien.
"""
import os, sys, csv, time, argparse, re, random, difflib, unicodedata
import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
try:
    sys.stdout.reconfigure(errors="replace")
except Exception:
    pass
import importlib.util


def _cargar(archivo, alias):
    """Carga un modulo de ESTA carpeta por su ruta exacta (evita choques de nombre con otros modulos)."""
    ruta = os.path.join(AQUI, archivo)
    if not os.path.exists(ruta):
        print("Falta el archivo", archivo, "en", AQUI)
        sys.exit(1)
    spec = importlib.util.spec_from_file_location(alias, ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


texto_voz = _cargar("texto_voz.py", "buzz_texto_voz")
vgpcodec = _cargar("vgpcodec.py", "buzz_vgpcodec")
if not hasattr(texto_voz, "segmentar") or not hasattr(vgpcodec, "encode"):
    print("Los archivos auxiliares no son los correctos.")
    print("  texto_voz.py :", os.path.join(AQUI, "texto_voz.py"), os.path.getsize(os.path.join(AQUI, "texto_voz.py")), "bytes")
    print("  contiene     :", [n for n in dir(texto_voz) if not n.startswith("_")][:12])
    print("Vuelve a copiar texto_voz.py y vgpcodec.py del kit a esta carpeta.")
    sys.exit(1)

SALIDA = os.path.join(AQUI, "salidas_preguntas")
SR_JUEGO = 22050
SEG_POR_CARACTER = 0.075            # ritmo medio esperado, para detectar trozos mal generados

# Variantes que se prueban, por orden, hasta que Whisper confirma que se oye el texto entero:
#   ("", None)      texto tal cual, ajustes normales
#   ("lead", None)  se antepone una palabra de sacrificio ("Pregunta.") y luego se corta: si XTTS se come el
#                   principio, se come ESA palabra y no la tuya
#   ("", 0.55)      lo mismo pero con menos "azar" (temperatura baja)
#   ("lead", 0.55)
VARIANTES = [("", None), ("lead", None), ("", 0.55), ("lead", 0.55)]
LEAD = {"es": "Pregunta.", "en": "Question."}


# ----------------------------------------------------------------------------------------------- utilidades

def importar_app():
    try:
        import app
        return app
    except Exception as e:
        print("No he podido cargar tu app.py (debe estar en esta misma carpeta):", e)
        sys.exit(1)


def a_numpy(wav):
    if hasattr(wav, "detach"):
        wav = wav.detach().cpu().numpy()
    return np.asarray(wav, dtype=np.float32).reshape(-1)


def remuestrear(x, sr_ori, sr_dst):
    if sr_ori == sr_dst:
        return np.asarray(x, dtype=np.float64)
    from scipy.signal import resample_poly
    from math import gcd
    g = gcd(sr_ori, sr_dst)
    return resample_poly(np.asarray(x, dtype=np.float64), sr_dst // g, sr_ori // g)


def recortar(x, sr, antes=0.12, despues=0.15):
    """Quita silencio/ruido al principio y al final de un trozo (umbral bajo: no se come consonantes suaves)."""
    if len(x) == 0:
        return x
    pico = float(np.max(np.abs(x))) or 1.0
    idx = np.where(np.abs(x) > 0.015 * pico)[0]
    if len(idx) == 0:
        return x
    a = max(0, idx[0] - int(antes * sr))
    b = min(len(x), idx[-1] + int(despues * sr))
    return x[a:b]


def normalizar(x, rms=7000.0, pico=26000.0):
    x = x - x.mean()
    r = float(np.sqrt(np.mean(x ** 2))) or 1.0
    y = x * (rms / r)
    m = float(np.max(np.abs(y))) or 1.0
    if m > pico:
        y *= pico / m
    return np.clip(y, -32768, 32767)


def limpia_xtts(t):
    """Texto tal como se lo damos a XTTS: sin los signos de apertura (¿ ¡), que a veces desconciertan el arranque."""
    t = t.replace("¿", "").replace("¡", "")
    return re.sub(r"\s+", " ", t).strip()


# ------------------------------------------------------------------------------------- comprobacion (Whisper)

def cargar_asr(tam, dev):
    try:
        from transformers import pipeline
        idx = 0 if getattr(dev, "type", "cpu") == "cuda" else -1
        print("Cargando Whisper-%s para comprobar lo que dice tu voz (la primera vez descarga ~150-300 MB)..." % tam)
        return pipeline("automatic-speech-recognition", model="openai/whisper-" + tam, device=idx)
    except Exception as e:
        print("No he podido cargar Whisper:", str(e)[:300])
        return None


def oir(asr, x, sr, idioma):
    """Texto que 'oye' Whisper en el audio x (float, sr)."""
    y = remuestrear(x, sr, 16000).astype(np.float32)
    pad = np.zeros(int(0.3 * 16000), dtype=np.float32)       # silencio a cada lado: Whisper tambien se come arranques secos
    y = np.concatenate([pad, y, pad])
    gk = {"language": "spanish" if idioma == "es" else "english", "task": "transcribe"}
    try:
        r = asr({"raw": y, "sampling_rate": 16000}, generate_kwargs=gk)
    except Exception:
        r = asr({"raw": y, "sampling_rate": 16000})
    return (r.get("text") if isinstance(r, dict) else str(r)) or ""


# Whisper escribe cifras ("2023", "45,94") y siglas ("UFC") donde nosotros mandamos palabras ("dos mil veintitres",
# "u efe ce"): esos tokens se ignoran en los dos lados para no dar por mala una toma buena.
_NUM = re.compile(
    r"^(\d+|cero|uno|un|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|trece|catorce|quince|dieci\w+|"
    r"veinte|veinti\w+|treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|noventa|cien|ciento|\w+cientos|\w+cientas|"
    r"mil|mill\w+|coma|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|"
    r"sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|"
    r"efe|ce|uve|ese|ele|eme|ene|erre|equis|zeta|hache|jota|pe|cu|ge|be|doble|ye|ka|te)$")


def pal(s):
    """Palabras en minuscula, sin acentos (la n con tilde se conserva), sin cifras/siglas/letras sueltas."""
    s = s.lower().replace("\u00f1", "\x01")
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").replace("\x01", "\u00f1")
    return [w for w in re.findall(r"[a-z\u00f1\x30-\x39]+", s) if len(w) > 1 and not _NUM.match(w)]


def parecido(a, b):
    if len(a) <= 2 or len(b) <= 2:
        return 1.0 if a == b else 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def puntuar(esperado, oido):
    """(fraccion de palabras esperadas que se oyen, primera palabra OK, ultima palabra OK)."""
    e, h = pal(esperado), pal(oido)
    if not e:
        return 1.0, True, True
    usados, ok = set(), 0
    for w in e:
        mejor, mj = 0.0, -1
        for j, v in enumerate(h):
            if j in usados:
                continue
            r = parecido(w, v)
            if r > mejor:
                mejor, mj = r, j
        if mejor >= 0.75:
            ok += 1
            usados.add(mj)
    primera = any(parecido(e[0], v) >= 0.75 for v in h[:3])
    ultima = any(parecido(e[-1], v) >= 0.75 for v in h[-3:])
    return ok / len(e), primera, ultima


# ---------------------------------------------------------------------------------------- sintesis por trozos

def inferir(modelo, gpt, spk, texto, idioma, velocidad, temp):
    kw = {"speed": float(velocidad)}
    if temp is not None:
        kw["temperature"] = float(temp)
    try:
        out = modelo.inference(texto, idioma, gpt, spk, **kw)
    except TypeError:
        try:
            out = modelo.inference(texto, idioma, gpt, spk, speed=float(velocidad))
        except TypeError:
            out = modelo.inference(texto, idioma, gpt, spk)
    return a_numpy(out["wav"])


def cortar_tras_primera_pausa(x, sr):
    """Para la variante 'lead': quita la palabra de sacrificio. Busca: voz (>=250 ms) + silencio (>=150 ms) + voz,
    y corta justo antes de que la voz vuelva. Devuelve None si no encuentra esa pausa."""
    hop = int(0.01 * sr)
    n = len(x) // hop
    if n < 30:
        return None
    rms = np.sqrt(np.mean(x[:n * hop].reshape(n, hop) ** 2, axis=1))
    umbral = 0.08 * float(np.percentile(rms, 95))
    if umbral <= 0:
        return None
    voz = rms > umbral
    i = 0
    while i < n and not voz[i]:                     # salta el silencio inicial
        i += 1
    j = i
    while j < n and voz[j]:
        j += 1
    if j - i < 25:                                   # la primera "palabra" debe durar >= 250 ms
        return None
    k = j
    while k < n and not voz[k]:
        k += 1
    if k >= n or k - j < 15:                         # silencio >= 150 ms y que luego vuelva la voz
        return None
    corte = max(0, k * hop - int(0.06 * sr))
    return x[corte:]


def una_toma(modelo, gpt, spk, texto, idioma, velocidad, variante, sr, asr):
    lead, temp = variante
    t = limpia_xtts(texto)
    if not lead:
        return inferir(modelo, gpt, spk, t, idioma, velocidad, temp)
    x = inferir(modelo, gpt, spk, LEAD[idioma] + " " + t, idioma, velocidad, temp)
    # Si Whisper no oye la palabra de sacrificio es que XTTS se la comio: entonces el resto ya esta entero
    if asr is not None:
        h = pal(oir(asr, x, sr, idioma))
        if not any(parecido(pal(LEAD[idioma])[0], v) >= 0.75 for v in h[:2]):
            return x
    return cortar_tras_primera_pausa(x, sr)


def trozo(modelo, gpt, spk, texto, idioma, velocidad, sr, asr, intentos, info):
    """Devuelve (audio, dudoso). Prueba variantes hasta que Whisper confirma el texto completo."""
    esperado = max(0.7, SEG_POR_CARACTER * len(texto))
    t = limpia_xtts(texto)
    mejor, mejor_p, mejor_oido, mejor_v = None, -9.0, "", 0
    for iv, var in enumerate(VARIANTES[:max(1, intentos)]):
        x = una_toma(modelo, gpt, spk, texto, idioma, velocidad, var, sr, asr)
        if x is None:
            continue
        if iv == 0:
            info["crudo"].append(x.copy())
        dur = len(x) / float(sr)
        if not (0.45 * esperado <= dur <= 2.0 * esperado + 0.8):
            pts, ok, oido = -1.0, False, "(duracion rara: %.1fs)" % dur
        elif asr is None:
            pts, ok, oido = 0.0, True, ""
        else:
            oido = oir(asr, x, sr, idioma)
            frac, p, u = puntuar(t, oido)
            pts = frac + 0.3 * p + 0.1 * u
            ok = frac >= 0.7 and p
        if pts > mejor_p or mejor is None:
            mejor, mejor_p, mejor_oido, mejor_v = x, pts, oido, iv
        if ok:
            info["pasos"].append((texto, iv, oido, True))
            return x, False
    info["pasos"].append((texto, mejor_v, mejor_oido, False))
    return mejor, True


def generar_clip(modelo, gpt, spk, pregunta, velocidad, sr_modelo, asr, intentos):
    info = {"crudo": [], "pasos": []}
    trozos, dudoso = [], False
    for idioma, texto in texto_voz.segmentar(pregunta):
        x, d = trozo(modelo, gpt, spk, texto, idioma, velocidad, sr_modelo, asr, intentos, info)
        dudoso = dudoso or d
        trozos.append(recortar(x, sr_modelo))
        trozos.append(np.zeros(int(0.07 * sr_modelo), dtype=np.float32))
    x = np.concatenate(trozos[:-1]) if len(trozos) > 1 else trozos[0]
    x = remuestrear(x, sr_modelo, SR_JUEGO)
    x = normalizar(x.astype(np.float64) * 32768.0)
    x = np.concatenate([np.zeros(int(0.10 * SR_JUEGO)), x, np.zeros(int(0.15 * SR_JUEGO))])
    crudo = None
    if info["crudo"]:
        c = np.concatenate(info["crudo"])
        crudo = normalizar(remuestrear(c, sr_modelo, SR_JUEGO) * 32768.0)
    return x, dudoso, info, crudo


def guardar_wav(ruta, x):
    import wave
    pcm = np.clip(np.round(x), -32768, 32767).astype('<i2').tobytes()
    with wave.open(ruta, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR_JUEGO); w.writeframes(pcm)


def escribir_atomico(ruta, datos):
    tmp = ruta + ".tmp"
    with open(tmp, "wb") as f:
        f.write(datos)
    os.replace(tmp, ruta)


# -------------------------------------------------------------------------------------------------- principal

def main():
    ap = argparse.ArgumentParser(description="Genera las preguntas del Buzz! con tu voz clonada")
    ap.add_argument("--voz", help="nombre de la voz guardada en tu app (carpeta voces\\)")
    ap.add_argument("--csv", default=os.path.join(AQUI, "preguntas_a_leer.csv"))
    ap.add_argument("--probar", action="store_true", help="solo 6 clips de prueba (no toca los definitivos)")
    ap.add_argument("--velocidad", type=float, default=1.0)
    ap.add_argument("--rehacer", action="store_true", help="vuelve a generar aunque ya existan")
    ap.add_argument("--clips", help="clips concretos separados por comas (para rehacer algunos)")
    ap.add_argument("--limite", type=int, default=0, help="maximo de clips en esta tanda (0 = todos)")
    ap.add_argument("--sin-wav", action="store_true", help="no guardar los .wav de escucha")
    ap.add_argument("--intentos", type=int, default=4, help="variantes que prueba por trozo (1-4, por defecto 4)")
    ap.add_argument("--asr", default="base", help="tamano de Whisper: tiny, base (defecto) o small (mas fino, mas lento)")
    ap.add_argument("--sin-verificar", action="store_true", help="no comprobar con Whisper (mas rapido, pero puede comerse palabras)")
    a = ap.parse_args()

    filas = []
    with open(a.csv, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            filas.append(r)
    if a.clips:
        quiero = set(c.strip() for c in a.clips.split(","))
        filas = [r for r in filas if r["clip"] in quiero]
    if a.probar:
        pasos = max(1, len(filas) // 6)
        filas = [filas[i] for i in range(0, len(filas), pasos)][:6]

    carpeta_vgp = os.path.join(SALIDA, "pruebas" if a.probar else "vgp")
    carpeta_wav = os.path.join(SALIDA, "pruebas" if a.probar else "wav")
    os.makedirs(carpeta_vgp, exist_ok=True)
    os.makedirs(carpeta_wav, exist_ok=True)

    pendientes = []
    for r in filas:
        ruta = os.path.join(carpeta_vgp, r["clip"] + ".vgp")
        if a.rehacer or a.probar or not os.path.exists(ruta):
            pendientes.append(r)
    print("Preguntas en la lista: %d | por generar ahora: %d" % (len(filas), len(pendientes)))
    if not pendientes:
        print("Nada que hacer: ya estan todas. Siguiente paso: crear_espspeak.py")
        return
    if a.limite:
        pendientes = pendientes[:a.limite]

    app = importar_app()
    nombre = a.voz
    if not nombre:
        voces = app.listar_voces()
        if not voces:
            print("No hay voces guardadas. Abre app.py, clona tu voz y pulsa 'Guardar esta voz'.")
            sys.exit(1)
        if len(voces) == 1:
            nombre = voces[0]
        else:
            for i, v in enumerate(voces, 1):
                print("  %d) %s" % (i, v))
            nombre = voces[int(input("Elige el numero de tu voz: ")) - 1]
    print("Voz:", nombre)
    gpt, spk, _meta = app.cargar_perfil(nombre)
    print("Cargando el modelo (la primera vez tarda)...")
    modelo = app.modelo_xtts()
    dev = next(modelo.parameters()).device
    gpt, spk = gpt.to(dev), spk.to(dev)
    sr_modelo = getattr(app, "SR_SALIDA", 24000)
    print("Dispositivo:", dev, "(si pone cpu, ira lento: mejor con tarjeta NVIDIA)")

    asr = None
    if not a.sin_verificar:
        asr = cargar_asr(a.asr, dev)
        if asr is None:
            print("\nSin Whisper no puedo comprobar que no se coma palabras.")
            print("Prueba:  pip install transformers   (en el mismo entorno)  o lanza con  --sin-verificar")
            sys.exit(1)

    dudosos = []
    t0 = time.time()
    hechos = 0
    try:
        for k, r in enumerate(pendientes, 1):
            x, dudoso, info, crudo = generar_clip(modelo, gpt, spk, r["pregunta"], a.velocidad, sr_modelo, asr, a.intentos)
            datos = vgpcodec.encode([int(round(v)) for v in x])
            escribir_atomico(os.path.join(carpeta_vgp, r["clip"] + ".vgp"), datos)
            if not a.sin_wav or a.probar:
                guardar_wav(os.path.join(carpeta_wav, r["clip"] + ".wav"), x)
            if a.probar and crudo is not None:
                guardar_wav(os.path.join(carpeta_wav, r["clip"] + "_crudo.wav"), crudo)
            hechos += 1
            if dudoso:
                dudosos.append(r["clip"])
            media = (time.time() - t0) / hechos
            resta = media * (len(pendientes) - k)
            print("[%d/%d] %s %s (%.1fs)%s | quedan ~%d min" % (
                k, len(pendientes), r["clip"], r["pregunta"][:50], len(x) / SR_JUEGO,
                "  <- REVISAR" if dudoso else "", resta / 60))
            if a.probar or dudoso:
                for texto, iv, oido, ok in info["pasos"]:
                    print("      %s variante %d | dice: %s" % ("OK " if ok else "?? ", iv + 1, oido.strip()[:90] or "-"))
    except KeyboardInterrupt:
        print("\nParado con Ctrl+C. Lo ya generado queda guardado; vuelve a lanzar el script para seguir.")
    if dudosos:
        ruta = os.path.join(SALIDA, "clips_a_revisar.txt")
        with open(ruta, "a", encoding="utf-8") as f:
            f.write("\n".join(dudosos) + "\n")
        print("Clips que conviene escuchar: %s" % ", ".join(dudosos))
        print("Lista guardada en", ruta, "- se rehacen con:  --rehacer --clips <numero>")
    print("Hechos ahora: %d. Carpeta: %s" % (hechos, carpeta_vgp))


if __name__ == "__main__":
    main()
