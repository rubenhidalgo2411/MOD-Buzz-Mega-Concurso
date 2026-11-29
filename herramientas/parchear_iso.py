# -*- coding: utf-8 -*-
"""
Sustituye ESPSPEAK.PAK y ESPROUND.PAK dentro del ISO del Buzz! SIN limite de tamano (es lo que haria PowerISO).

Como funciona: copia tu ISO a un archivo NUEVO (el original no se toca) y mete los dos archivos nuevos en el sitio
de los viejos (si caben, como es tu caso) o al final del ISO (si son mas grandes), y actualiza el indice del ISO.
El resto del disco queda byte a byte igual.
Solo usa Python (nada que instalar).

Uso (PowerShell, en la carpeta paquete_buzz):
    python parchear_iso.py --iso "C:\\ruta\\Buzz! El Mega Concurso (Spain).iso"
    python parchear_iso.py --iso "..." --salida "C:\\ruta\\Buzz NUEVO.iso"
    python parchear_iso.py --iso "..." --solo-mostrar        <- solo mira el ISO y dice lo que haria
Por defecto coge  salida\\ESPSPEAK.PAK  y  ESPROUND.PAK  de esta carpeta, y crea "<nombre> NUEVO.iso" junto al ISO.
"""
import os, sys, struct, shutil, hashlib, argparse, time

try:
    sys.stdout.reconfigure(errors="replace")
except Exception:
    pass

SEC = 2048
AQUI = os.path.dirname(os.path.abspath(__file__))


def u32(b, o):
    return struct.unpack_from("<I", b, o)[0]


def both32(v):
    return struct.pack("<I", v) + struct.pack(">I", v)


def sectores(n):
    return (n + SEC - 1) // SEC


# ----------------------------------------------------------------------------------------- lectura del ISO

def descriptores(f):
    """Devuelve (pvd_lba, [joliet_lba...], hay_udf)."""
    pvd, jol, udf = None, [], False
    lba = 16
    while lba < 64:
        f.seek(lba * SEC)
        b = f.read(SEC)
        if len(b) < SEC:
            break
        ident = b[1:6]
        if ident in (b"BEA01", b"NSR02", b"NSR03", b"TEA01"):
            udf = udf or ident in (b"NSR02", b"NSR03")
        elif ident == b"CD001":
            t = b[0]
            if t == 1 and pvd is None:
                pvd = lba
            elif t == 2 and b[88:91] in (b"%/@", b"%/C", b"%/E"):
                jol.append(lba)
            elif t == 255:
                # sigue mirando unos sectores por si hay UDF despues del terminador
                for extra in range(lba + 1, lba + 4):
                    f.seek(extra * SEC)
                    c = f.read(SEC)
                    if c[1:6] in (b"NSR02", b"NSR03"):
                        udf = True
                break
        lba += 1
    return pvd, jol, udf


def registros(f, lba, tam):
    """Recorre un directorio: devuelve [(posicion_absoluta_en_disco, bytes_del_registro)]."""
    f.seek(lba * SEC)
    datos = f.read(sectores(tam) * SEC)
    out, pos = [], 0
    while pos < tam:
        ln = datos[pos] if pos < len(datos) else 0
        if ln == 0:
            pos = (pos // SEC + 1) * SEC
            continue
        out.append((lba * SEC + pos, datos[pos:pos + ln]))
        pos += ln
    return out


def nombre_reg(r, joliet):
    nl = r[32]
    raw = r[33:33 + nl]
    if joliet:
        s = raw.decode("utf-16-be", errors="replace")
    else:
        s = raw.decode("latin-1")
    s = s.split(";")[0].upper()
    return s[:-1] if s.endswith(".") and len(s) > 1 else s


def raiz(f, vd_lba):
    f.seek(vd_lba * SEC + 156)
    r = f.read(34)
    return u32(r, 2), u32(r, 10)


def buscar(f, vd_lba, ruta, joliet):
    """Busca 'ESP/ESPSPEAK.PAK' -> (pos_registro_en_disco, lba, tam) o None."""
    lba, tam = raiz(f, vd_lba)
    partes = [p.upper() for p in ruta.replace("\\", "/").split("/") if p]
    for i, p in enumerate(partes):
        ultimo = i == len(partes) - 1
        hallado = None
        for pos, r in registros(f, lba, tam):
            if r[32] == 1 and r[33] in (0, 1):
                continue                                    # '.' y '..'
            es_dir = bool(r[25] & 2)
            if nombre_reg(r, joliet) == p and es_dir != ultimo:
                hallado = (pos, u32(r, 2), u32(r, 10))
                break
        if hallado is None:
            return None
        if ultimo:
            return hallado
        lba, tam = hallado[1], hallado[2]
    return None


def cabe_en_sitio(lugares, tam):
    """True si el archivo nuevo cabe en el hueco del viejo (y todos los arboles del ISO coinciden)."""
    ps = set((l[4], l[5]) for l in lugares)
    return len(ps) == 1 and sectores(tam) <= sectores(lugares[0][5])


def hash_trozo(f, lba, tam):
    h = hashlib.sha256()
    f.seek(lba * SEC)
    resta = tam
    while resta > 0:
        b = f.read(min(resta, 8 << 20))
        if not b:
            break
        h.update(b)
        resta -= len(b)
    return h.hexdigest(), tam - resta


def hash_archivo(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for b in iter(lambda: f.read(8 << 20), b""):
            h.update(b)
    return h.hexdigest()


# ------------------------------------------------------------------------------------------------- principal

def main():
    ap = argparse.ArgumentParser(description="Sustituye archivos dentro del ISO del Buzz! (sin limite de tamano)")
    ap.add_argument("--iso", help="ISO original")
    ap.add_argument("--salida", help="ISO nuevo (por defecto: junto al original, con ' NUEVO' en el nombre)")
    ap.add_argument("--espspeak", default=os.path.join(AQUI, "salida", "ESPSPEAK.PAK"))
    ap.add_argument("--espround", default=os.path.join(AQUI, "ESPROUND.PAK"))
    ap.add_argument("--solo-mostrar", action="store_true", help="solo analiza el ISO, no crea nada")
    a = ap.parse_args()

    iso = a.iso or input("Ruta del ISO original (puedes arrastrar el archivo aqui): ").strip().strip('"')
    iso = os.path.abspath(iso)
    if not os.path.isfile(iso):
        raise SystemExit("No encuentro el ISO: " + iso)
    nuevos = [("ESP/ESPSPEAK.PAK", a.espspeak), ("ESP/ESPROUND.PAK", a.espround)]
    for _, p in nuevos:
        if not os.path.isfile(p):
            raise SystemExit("Falta el archivo nuevo: " + p)
    if a.salida:
        salida = os.path.abspath(a.salida)
    else:
        base, ext = os.path.splitext(iso)
        salida = base + " NUEVO" + (ext or ".iso")
    if os.path.normcase(salida) == os.path.normcase(iso):
        raise SystemExit("El ISO nuevo no puede ser el mismo archivo que el original.")

    tam_iso = os.path.getsize(iso)
    print("ISO original :", iso, "(%.1f MB)" % (tam_iso / 1e6))

    with open(iso, "rb") as f:
        pvd, jol, udf = descriptores(f)
        if pvd is None:
            raise SystemExit("Esto no parece un ISO normal (sectores de 2048 bytes con 'CD001'). No lo toco.")
        f.seek(pvd * SEC + 80)
        vol = u32(f.read(4), 0)
        arboles = [("ISO9660", pvd, False)] + [("Joliet", j, True) for j in jol]
        print("Arboles de archivos:", ", ".join(n for n, _, _ in arboles),
              "| tamano segun el disco: %d sectores" % vol)
        if udf:
            print("Aviso: el ISO lleva ademas estructura UDF. PCSX2 lee la parte ISO9660, que si se actualiza.")
        plan = []                                       # (ruta, archivo_nuevo, [(arbol, pos, lba, tam)])
        for ruta, p in nuevos:
            lugares = []
            for nom, vd, jo in arboles:
                h = buscar(f, vd, ruta, jo)
                if h is None:
                    raise SystemExit("No encuentro %s dentro del ISO (arbol %s)." % (ruta, nom))
                lugares.append((nom, jo, vd) + h)
            plan.append((ruta, p, lugares))
            n0 = lugares[0]
            print("  %-18s ahora: sector %d, %d bytes  ->  nuevo: %d bytes" % (
                ruta, n0[4], n0[5], os.path.getsize(p)))

    if a.solo_mostrar:
        print("\n(Solo analisis: no se ha creado nada.)")
        return

    extra = sum(os.path.getsize(p) + SEC for _, p, lug in plan if not cabe_en_sitio(lug, os.path.getsize(p)))
    necesario = tam_iso + extra + (100 << 20)
    libre = shutil.disk_usage(os.path.dirname(salida) or ".").free
    if libre < necesario:
        raise SystemExit("Falta espacio: hacen falta %.1f GB libres y hay %.1f GB." % (necesario / 1e9, libre / 1e9))

    t0 = time.time()
    print("\n1/4 Copiando el ISO (unos minutos)...")
    with open(iso, "rb") as o, open(salida, "wb") as d:
        hecho = 0
        while True:
            b = o.read(16 << 20)
            if not b:
                break
            d.write(b)
            hecho += len(b)
            print("\r    %d%%" % (100 * hecho // tam_iso), end="", flush=True)
    print("\r    100%    ")

    print("2/4 Metiendo los archivos nuevos...")
    with open(salida, "r+b") as d:
        siguiente = max(vol, sectores(tam_iso))          # donde empieza el espacio libre del final
        d.seek(0, 2)
        if d.tell() < siguiente * SEC:
            d.write(b"\0" * (siguiente * SEC - d.tell()))
        colocados = {}
        total = vol
        for ruta, p, lugares in plan:
            tam = os.path.getsize(p)
            olba, otam = lugares[0][4], lugares[0][5]
            if cabe_en_sitio(lugares, tam):
                destino, modo, reserva = olba, "en el sitio del viejo", sectores(otam)
            else:
                destino, modo, reserva = siguiente, "al final del ISO", sectores(tam)
                siguiente += reserva
                total = max(total, siguiente)
            d.seek(destino * SEC)
            with open(p, "rb") as s_:
                shutil.copyfileobj(s_, d, 16 << 20)
            relleno = reserva * SEC - tam
            if relleno:
                d.write(b"\0" * relleno)
            colocados[ruta] = (destino, tam)
            print("    %-18s %s" % (ruta, modo))

        print("3/4 Actualizando el indice del ISO...")
        for ruta, p, lugares in plan:
            nlba, ntam = colocados[ruta]
            for nom, jo, vd, pos, _olba, _otam in lugares:
                d.seek(pos + 2)
                d.write(both32(nlba))
                d.seek(pos + 10)
                d.write(both32(ntam))
        for nom, vd, jo in arboles:
            d.seek(vd * SEC + 80)
            d.write(both32(total))
        d.flush()

    print("4/4 Comprobando el ISO nuevo (lo vuelve a leer y compara)...")
    with open(salida, "rb") as f:
        pvd2, jol2, _ = descriptores(f)
        for ruta, p, _ in plan:
            esperado = hash_archivo(p)
            for nom, vd, jo in [("ISO9660", pvd2, False)] + [("Joliet", j, True) for j in jol2]:
                h = buscar(f, vd, ruta, jo)
                if h is None:
                    raise SystemExit("ERROR: no encuentro %s en el ISO nuevo (%s)." % (ruta, nom))
                _, lba, tam = h
                hs, leidos = hash_trozo(f, lba, tam)
                if tam != os.path.getsize(p) or leidos != tam or hs != esperado:
                    raise SystemExit("ERROR: %s no coincide en el ISO nuevo (%s). Borra %s y avisame." % (ruta, nom, salida))
            print("    OK", ruta)
        f.seek(pvd2 * SEC + 80)
        if u32(f.read(4), 0) * SEC > os.path.getsize(salida):
            raise SystemExit("ERROR: el tamano del disco no cuadra.")

    print("\nLISTO en %.0f s. ISO nuevo:\n  %s  (%.1f MB)" % (time.time() - t0, salida, os.path.getsize(salida) / 1e6))
    print("Conserva el original. Prueba el nuevo en PCSX2.")


if __name__ == "__main__":
    main()
