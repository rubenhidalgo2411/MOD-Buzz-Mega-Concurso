# -*- coding: utf-8 -*-
"""
Crea un ESPSPEAK.PAK NUEVO con las voces de las preguntas cambiadas.
NO modifica tu ISO ni el original: lee D:\\ESP\\ESPSPEAK.PAK y escribe una copia en la carpeta "salida".

Uso:
    python crear_espspeak.py
    python crear_espspeak.py --origen "D:\\ESP\\ESPSPEAK.PAK"
Las voces salen de  salidas_preguntas\\vgp  (las que generaste con tu voz). Si falta alguna y tienes
voces_respaldo.bin (opcional), usa esa; si no, la deja SIN voz (el presentador se queda callado en esa pregunta).
"""
import os, sys, csv, struct, zlib, argparse, io
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
try:
    sys.stdout.reconfigure(errors="replace")
except Exception:
    pass

def u16(b, o): return struct.unpack_from('<H', b, o)[0]
def u32(b, o): return struct.unpack_from('<I', b, o)[0]

def cargar_respaldo(ruta):
    d = {}
    b = open(ruta, 'rb').read()
    assert b[:4] == b'BZV1', "voces_respaldo.bin no es valido"
    n = u32(b, 4); p = 8
    for _ in range(n):
        nombre = b[p:p+10].decode('ascii'); ln = u32(b, p + 10); p += 14
        d[nombre] = b[p:p+ln]; p += ln
    return d

def silencio_vgp():
    """Clip de silencio valido (para preguntas sin voz)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("buzz_vgpcodec", os.path.join(AQUI, "vgpcodec.py"))
    v = importlib.util.module_from_spec(spec); spec.loader.exec_module(v)
    return v.encode([0] * 4000)

def parchear(origen, nuevos, destino):
    f = open(origen, 'rb'); f.seek(0, 2); size = f.tell()
    tail = min(size, 65557); f.seek(size - tail); t = f.read(tail)
    e = t.rfind(b'PK\x05\x06')
    if e < 0: raise SystemExit("No parece un .PAK/.ZIP valido (no encuentro el final).")
    n = u16(t, e + 10); cdsize = u32(t, e + 12); cdoff = u32(t, e + 16); clen = u16(t, e + 20)
    comment = t[e + 22:e + 22 + clen]
    if cdoff == 0xFFFFFFFF or n == 0xFFFF: raise SystemExit("ZIP64 no soportado")
    f.seek(cdoff); cd = f.read(cdsize)
    ents = []; o = 0
    for i in range(n):
        if u32(cd, o) != 0x02014b50: raise SystemExit("Directorio central danado")
        nl, el, cl = u16(cd, o + 28), u16(cd, o + 30), u16(cd, o + 32)
        L = 46 + nl + el + cl
        ents.append({'cd': bytearray(cd[o:o+L]), 'name': cd[o+46:o+46+nl].decode('latin-1'),
                     'flags': u16(cd, o + 8), 'csize': u32(cd, o + 20), 'off': u32(cd, o + 42)})
        o += L
    orden = sorted(ents, key=lambda x: x['off'])
    out = open(destino, 'wb'); usados = set(); hechos = 0
    for k, en in enumerate(orden):
        f.seek(en['off']); h = bytearray(f.read(30))
        if u32(h, 0) != 0x04034b50: raise SystemExit("Cabecera local danada en " + en['name'])
        nl, el = u16(h, 26), u16(h, 28); h += f.read(nl + el)
        base = en['name'].split('/')[-1]
        clave = base[:-4] if base.lower().endswith('.vgp') else None
        nuevo_off = out.tell()
        if clave in nuevos:
            d = nuevos[clave]; crc = zlib.crc32(d) & 0xFFFFFFFF
            struct.pack_into('<H', h, 8, 0)
            struct.pack_into('<H', h, 6, u16(h, 6) & ~8)
            struct.pack_into('<III', h, 14, crc, len(d), len(d))
            out.write(h); out.write(d)
            cdb = en['cd']
            struct.pack_into('<H', cdb, 10, 0); struct.pack_into('<H', cdb, 8, u16(cdb, 8) & ~8)
            struct.pack_into('<III', cdb, 16, crc, len(d), len(d))
            usados.add(clave); hechos += 1
        else:
            out.write(h); rem = en['csize']
            while rem > 0:
                b = f.read(min(rem, 1 << 20))
                if not b: raise SystemExit("Fin de archivo inesperado")
                out.write(b); rem -= len(b)
            if en['flags'] & 8:
                dd = f.read(4)
                out.write(dd + f.read(12 if u32(dd, 0) == 0x08074b50 else 8))
        struct.pack_into('<I', en['cd'], 42, nuevo_off)
        if k % 3000 == 0 and k: print("  %d de %d archivos copiados..." % (k, n))
    cdn = out.tell()
    for en in ents: out.write(bytes(en['cd']))
    cde = out.tell()
    out.write(struct.pack('<IHHHHIIH', 0x06054b50, 0, 0, n, n, cde - cdn, cdn, len(comment)) + comment)
    out.close(); f.close()
    return n, hechos, [k for k in nuevos if k not in usados]

def comprobar(destino, n_esperado, nuevos):
    import zipfile
    z = zipfile.ZipFile(destino)
    if len(z.namelist()) != n_esperado: raise SystemExit("ERROR: el numero de archivos no coincide")
    ok = 0
    for info in z.infolist():
        base = info.filename.split('/')[-1]
        clave = base[:-4] if base.lower().endswith('.vgp') else None
        if clave in nuevos:
            if z.read(info.filename) != nuevos[clave] or info.compress_type != 0:
                raise SystemExit("ERROR: voz mal escrita en " + info.filename)
            ok += 1
    return ok

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--origen", default=r"D:\ESP\ESPSPEAK.PAK")
    ap.add_argument("--voces", default=os.path.join(AQUI, "salidas_preguntas", "vgp"))
    ap.add_argument("--respaldo", default=os.path.join(AQUI, "voces_respaldo.bin"))
    ap.add_argument("--lista", default=os.path.join(AQUI, "preguntas_a_leer.csv"))
    ap.add_argument("--salida", default=os.path.join(AQUI, "salida", "ESPSPEAK.PAK"))
    a = ap.parse_args()
    if not os.path.exists(a.origen):
        a.origen = input("No encuentro %s. Escribe la ruta de tu ESPSPEAK.PAK (con el ISO montado): " % a.origen).strip('"')
    if not os.path.exists(a.origen): raise SystemExit("No encuentro " + a.origen)
    clips = [r["clip"] for r in csv.DictReader(open(a.lista, encoding="utf-8-sig", newline=""), delimiter=";")]
    nuevos = {}; propias = respaldo = 0
    if os.path.exists(a.respaldo):
        for k, v in cargar_respaldo(a.respaldo).items():
            if k in clips: nuevos[k] = v; respaldo += 1
    for c in clips:
        r = os.path.join(a.voces, c + ".vgp")
        if os.path.exists(r):
            if c in nuevos: respaldo -= 1
            nuevos[c] = open(r, 'rb').read(); propias += 1
    sin = [c for c in clips if c not in nuevos]
    if sin:
        sil = silencio_vgp()
        for c in sin: nuevos[c] = sil
    print("Preguntas nuevas: %d | con TU voz: %d | con voz de respaldo: %d | SIN voz (silencio): %d" % (
        len(clips), propias, respaldo, len(sin)))
    if sin: print("  (genera las que faltan con generar_voz_propia.py y vuelve a ejecutar esto)")
    os.makedirs(os.path.dirname(a.salida), exist_ok=True)
    print("Creando", a.salida, "(unos 600 MB, tarda un par de minutos)...")
    n, hechos, no_enc = parchear(a.origen, nuevos, a.salida)
    print("Archivos en el PAK:", n, "| voces sustituidas:", hechos)
    if no_enc: print("OJO: %d clips no existen en tu ESPSPEAK.PAK, p.ej. %s" % (len(no_enc), no_enc[0]))
    print("Comprobando el archivo creado...")
    ok = comprobar(a.salida, n, nuevos)
    print("Comprobacion correcta: %d voces verificadas." % ok)
    print("\nLISTO. Con PowerISO abre tu ISO y sustituye en la carpeta ESP:\n  ESPSPEAK.PAK (el de la carpeta 'salida')\n  ESPROUND.PAK (el de las preguntas)\ny guarda el ISO como archivo NUEVO (conserva siempre el original).")

if __name__ == "__main__":
    main()
