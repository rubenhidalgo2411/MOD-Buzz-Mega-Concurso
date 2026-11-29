# -*- coding: utf-8 -*-
"""
Prepara las voces para subirlas al proyecto: mete los 804 clips en datos/voces_1.zip, voces_2.zip...
(trozos de unos 20 MB, para que se puedan subir a GitHub desde el navegador).

Elige UNA de estas dos fuentes:
  --vgp  CARPETA        la carpeta con los .vgp generados (la de  salidas_preguntas\\vgp)
  --espspeak ARCHIVO    tu ESPSPEAK.PAK ya modificado (con tus voces dentro): saca de ahi los 804 clips

Ejemplos:
  python empaquetar_mis_voces.py --vgp "C:\\Users\\ruben\\Downloads\\ClonarVoces\\salidas_preguntas\\vgp"
  python empaquetar_mis_voces.py --espspeak ".\\salida\\ESPSPEAK.PAK"
"""
import os, sys, csv, zipfile, argparse, glob

AQUI = os.path.dirname(os.path.abspath(__file__))
DATOS = os.path.join(os.path.dirname(AQUI), "datos")
TROZO = 20 * 1000 * 1000


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vgp")
    ap.add_argument("--espspeak")
    ap.add_argument("--salida", default=DATOS)
    a = ap.parse_args()
    if bool(a.vgp) == bool(a.espspeak):
        raise SystemExit(__doc__)
    clips = [r["clip"] for r in csv.DictReader(
        open(os.path.join(DATOS, "preguntas_a_leer.csv"), encoding="utf-8-sig", newline=""), delimiter=";")]
    voces = {}
    if a.vgp:
        for c in clips:
            p = os.path.join(a.vgp, c + ".vgp")
            if os.path.isfile(p):
                voces[c] = open(p, "rb").read()
    else:
        quiero = set(clips)
        with zipfile.ZipFile(a.espspeak) as z:
            for info in z.infolist():
                base = info.filename.replace("\\", "/").split("/")[-1]
                if base.lower().endswith(".vgp") and base[:-4] in quiero:
                    voces[base[:-4]] = z.read(info)
    faltan = [c for c in clips if c not in voces]
    if faltan:
        raise SystemExit("Faltan %d de %d voces (p. ej. %s). No se crea nada." % (len(faltan), len(clips), faltan[0]))
    vacios = [c for c, d in voces.items() if len(d) < 100]
    if vacios:
        raise SystemExit("Hay clips vacios o rotos (p. ej. %s)." % vacios[0])
    os.makedirs(a.salida, exist_ok=True)
    for v in glob.glob(os.path.join(a.salida, "voces_*.zip")):
        os.remove(v)
    partes, actual, tam = [], [], 0
    for c in clips:
        if actual and tam + len(voces[c]) > TROZO:
            partes.append(actual)
            actual, tam = [], 0
        actual.append(c)
        tam += len(voces[c])
    partes.append(actual)
    total = 0
    for i, parte in enumerate(partes, 1):
        ruta = os.path.join(a.salida, "voces_%d.zip" % i)
        with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as z:
            for c in parte:
                z.writestr(c + ".vgp", voces[c])
        total += os.path.getsize(ruta)
        print("  %s  (%d clips, %.1f MB)" % (ruta, len(parte), os.path.getsize(ruta) / 1e6))
    print("LISTO: %d voces en %d archivos (%.1f MB). Sube la carpeta 'datos' completa al repositorio." % (
        len(clips), len(partes), total / 1e6))


if __name__ == "__main__":
    main()
