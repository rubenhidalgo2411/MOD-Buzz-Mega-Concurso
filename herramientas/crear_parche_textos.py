# -*- coding: utf-8 -*-
"""
Crea datos/parche_textos.json: solo los textos que cambian entre un ESPROUND.PAK original y uno modificado.
(No contiene texto original del juego: de cada linea cambiada solo guarda una huella para comprobar que el ISO es el correcto.)

Uso:
    python crear_parche_textos.py ESPROUND_ORIGINAL.PAK ESPROUND_MODIFICADO.PAK ..\\datos\\parche_textos.json
"""
import os, sys, json, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import buzztool as bt


def huella(s):
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:12]


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main(orig, mod, salida):
    grupos = bt.make_groups(bt.load_tables(orig))
    nuevas = {t.tid: t.strings for t in bt.load_tables(mod)}
    tablas, total = {}, 0
    for fname, g, strings, members, media in grupos:
        versiones = [nuevas[t.tid] for t in members]
        if any(v != versiones[0] for v in versiones):
            raise SystemExit("Las tablas de %s no cambian igual; este formato de parche no lo admite." % fname)
        new = versiones[0]
        if len(new) != len(strings):
            raise SystemExit("%s: distinto numero de cadenas" % fname)
        cambios = [[i, huella(a), b] for i, (a, b) in enumerate(zip(strings, new)) if a != b]
        if cambios:
            tablas[fname] = cambios
            total += len(cambios)
    datos = {
        "version": 1,
        "original": {"tamano": os.path.getsize(orig), "sha256": sha256(orig)},
        "resultado": {"tamano": os.path.getsize(mod), "sha256": sha256(mod)},
        "tablas": tablas,
    }
    with open(salida, "w", encoding="utf-8", newline="\n") as f:
        json.dump(datos, f, ensure_ascii=False, separators=(",", ":"))
    print("Parche: %d archivos de texto, %d lineas cambiadas -> %s (%d bytes)" % (
        len(tablas), total, salida, os.path.getsize(salida)))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print(__doc__)
        sys.exit(2)
    main(*sys.argv[1:])
