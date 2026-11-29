# -*- coding: utf-8 -*-
"""
Instala el mod en TU copia del Buzz! El Mega Concurso (PS2, Espana).

Crea un ISO NUEVO con las preguntas actualizadas y la voz nueva. El ISO original no se toca.
No hace falta nada mas que Python: todo lo del juego sale de TU ISO; este proyecto solo trae los cambios.

Uso normal: arrastra tu ISO encima de INSTALAR.bat (o haz doble clic y pega la ruta).
Desde la terminal:  python instalar_mod.py --iso "C:\\ruta\\Buzz.iso" [--salida "C:\\ruta\\Buzz MOD.iso"]
"""
import os, sys, io, csv, json, glob, time, shutil, hashlib, zipfile, argparse, tempfile, subprocess, contextlib

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
DATOS = os.path.join(RAIZ, "datos")
sys.path.insert(0, AQUI)
try:
    sys.stdout.reconfigure(errors="replace")
except Exception:
    pass

import buzztool as bt
import parchear_iso as pi
import crear_espspeak as ce

SEC = 2048


class Fallo(Exception):
    pass


def sha256_archivo(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for b in iter(lambda: f.read(8 << 20), b""):
            h.update(b)
    return h.hexdigest()


def extraer(f, lba, tam, destino, titulo):
    f.seek(lba * SEC)
    resta, hecho = tam, 0
    with open(destino, "wb") as d:
        while resta > 0:
            b = f.read(min(resta, 16 << 20))
            if not b:
                raise Fallo("El ISO esta incompleto o danado (se acaba antes de tiempo).")
            d.write(b)
            resta -= len(b)
            hecho += len(b)
            if tam > (50 << 20):
                print("\r    %s: %d%%" % (titulo, 100 * hecho // tam), end="", flush=True)
    if tam > (50 << 20):
        print("\r    %s: 100%%      " % titulo)


@contextlib.contextmanager
def callado():
    antes = sys.stdout
    sys.stdout = io.StringIO()
    try:
        yield
    finally:
        sys.stdout = antes


def construir_espround(original, parche, destino, tmp):
    d = os.path.join(tmp, "textos")
    try:
        with callado():
            bt.cmd_exportar(original, d)
        grupos = {g[0]: g for g in bt.make_groups(bt.load_tables(original))}
        total = 0
        for fname, cambios in parche["tablas"].items():
            if fname not in grupos:
                raise Fallo("Tu ISO no es la version esperada (falta la tabla %s)." % fname)
            _, g, strings, members, media = grupos[fname]
            nuevo = list(strings)
            for idx, huella, texto in cambios:
                if idx >= len(nuevo) or hashlib.sha1(nuevo[idx].encode("utf-8")).hexdigest()[:12] != huella:
                    raise Fallo("Tu ISO no es la version esperada (el texto %s #%d no coincide)." % (fname, idx))
                nuevo[idx] = texto
                total += 1
            bt.write_group(d, fname, g, nuevo, members, media)
        with callado():
            bt.cmd_construir(original, d, destino, force_chars=True, force_media=True)
    except bt.Error as e:
        raise Fallo("No se pudieron aplicar los textos: %s" % e)
    return total


def cargar_voces(clips):
    zips = sorted(glob.glob(os.path.join(DATOS, "voces*.zip")))
    if not zips:
        raise Fallo("No encuentro los archivos de voces (datos\\voces_1.zip ...). Descarga el proyecto completo.")
    nuevos = {}
    for z in zips:
        with zipfile.ZipFile(z) as zz:
            for info in zz.infolist():
                base = info.filename.replace("\\", "/").split("/")[-1]
                if base.lower().endswith(".vgp"):
                    nuevos[base[:-4]] = zz.read(info)
    faltan = [c for c in clips if c not in nuevos]
    if faltan:
        raise Fallo("Faltan %d voces en datos\\voces*.zip (p. ej. %s)." % (len(faltan), faltan[0]))
    return {c: nuevos[c] for c in clips}


def nombre_libre(base):
    if not os.path.exists(base):
        return base
    raiz, ext = os.path.splitext(base)
    n = 2
    while os.path.exists("%s (%d)%s" % (raiz, n, ext)):
        n += 1
    return "%s (%d)%s" % (raiz, n, ext)


def instalar(iso, salida):
    parche = json.load(open(os.path.join(DATOS, "parche_textos.json"), encoding="utf-8"))
    clips = [r["clip"] for r in csv.DictReader(
        open(os.path.join(DATOS, "preguntas_a_leer.csv"), encoding="utf-8-sig", newline=""), delimiter=";")]
    tam_iso = os.path.getsize(iso)
    print("ISO:", iso, "(%.1f MB)" % (tam_iso / 1e6))

    with open(iso, "rb") as f:
        pvd, jol, _udf = pi.descriptores(f)
        if pvd is None:
            raise Fallo("Eso no parece un ISO de PS2 (no encuentro el indice del disco).")
        f.seek(pvd * SEC + 40)
        etiqueta = f.read(32).decode("latin-1").strip()
        hr = pi.buscar(f, pvd, "ESP/ESPROUND.PAK", False)
        hs = pi.buscar(f, pvd, "ESP/ESPSPEAK.PAK", False)
    if hr is None or hs is None:
        raise Fallo("No encuentro ESP\\ESPROUND.PAK / ESPSPEAK.PAK dentro del ISO.\n"
                    "Este mod es solo para 'Buzz! El Mega Concurso' (version de Espana).")
    print("Disco:", etiqueta or "(sin nombre)")

    carpeta = os.path.dirname(salida) or "."
    libre = shutil.disk_usage(carpeta).free
    necesario = tam_iso + hs[2] * 2 + (200 << 20)
    if libre < necesario:
        raise Fallo("Falta espacio en el disco: hacen falta %.1f GB libres y hay %.1f GB." % (
            necesario / 1e9, libre / 1e9))

    tmp = tempfile.mkdtemp(prefix="buzz_tmp_", dir=carpeta)
    empezado = False
    try:
        er0 = os.path.join(tmp, "ESPROUND_ORIGINAL.PAK")
        er1 = os.path.join(tmp, "ESPROUND.PAK")
        es0 = os.path.join(tmp, "ESPSPEAK_ORIGINAL.PAK")
        es1 = os.path.join(tmp, "ESPSPEAK.PAK")

        print("\n1/5 Leyendo las preguntas de tu ISO...")
        with open(iso, "rb") as f:
            extraer(f, hr[1], hr[2], er0, "ESPROUND.PAK")
        h = sha256_archivo(er0)
        if h == parche["resultado"]["sha256"]:
            raise Fallo("Este ISO YA tiene el mod instalado. No hace falta hacer nada.")
        if h != parche["original"]["sha256"]:
            raise Fallo("Este ISO no es el 'Buzz! El Mega Concurso' original de Espana "
                        "(las preguntas no coinciden).\nUsa un volcado limpio y sin modificar.")

        print("2/5 Aplicando las preguntas nuevas...")
        n = construir_espround(er0, parche, er1, tmp)
        if sha256_archivo(er1) != parche["resultado"]["sha256"]:
            raise Fallo("El resultado de las preguntas no sale como se esperaba. Avisa en el proyecto.")
        print("    %d lineas de texto actualizadas. Comprobado." % n)
        os.remove(er0)
        shutil.rmtree(os.path.join(tmp, "textos"), ignore_errors=True)

        print("3/5 Leyendo las voces de tu ISO...")
        with open(iso, "rb") as f:
            extraer(f, hs[1], hs[2], es0, "ESPSPEAK.PAK")

        print("4/5 Metiendo las voces nuevas (unos minutos)...")
        voces = cargar_voces(clips)
        with callado():
            nf, hechos, no_enc = ce.parchear(es0, voces, es1)
        if no_enc or hechos != len(clips):
            raise Fallo("Tu ESPSPEAK.PAK no tiene todos los clips esperados (%d no encontrados)." % len(no_enc))
        with callado():
            ok = ce.comprobar(es1, nf, voces)
        print("    %d voces nuevas colocadas y comprobadas." % ok)
        os.remove(es0)

        print("\n5/5 Creando el ISO nuevo...")
        empezado = True
        sys.stdout.flush()
        r = subprocess.call([sys.executable, os.path.join(AQUI, "parchear_iso.py"), "--iso", iso,
                             "--salida", salida, "--espspeak", es1, "--espround", er1])
        if r != 0:
            raise Fallo("No se pudo crear el ISO nuevo (ver el mensaje de arriba).")
    except BaseException:
        if empezado and os.path.exists(salida):
            try:
                os.remove(salida)
            except OSError:
                pass
        raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description="Instala el mod en tu ISO de Buzz! El Mega Concurso (Espana)")
    ap.add_argument("iso_pos", nargs="?", help="ISO original (tambien vale --iso)")
    ap.add_argument("--iso")
    ap.add_argument("--salida", help="ISO nuevo (por defecto: junto al original, con ' MOD' en el nombre)")
    a = ap.parse_args()
    t0 = time.time()
    print("=" * 62)
    print(" Buzz! El Mega Concurso (PS2, Espana)  -  instalador del mod")
    print("=" * 62)
    try:
        iso = a.iso or a.iso_pos
        if not iso:
            iso = input("Arrastra aqui tu ISO del juego (o escribe la ruta) y pulsa Intro:\n> ")
        iso = os.path.abspath(iso.strip().strip('"').strip("'"))
        if not os.path.isfile(iso):
            raise Fallo("No encuentro el archivo: " + iso)
        if not iso.lower().endswith(".iso"):
            print("Aviso: el archivo no acaba en .iso; se intenta igualmente.")
        if a.salida:
            salida = os.path.abspath(a.salida)
        else:
            base, ext = os.path.splitext(iso)
            salida = nombre_libre(base + " MOD" + (ext or ".iso"))
        if os.path.normcase(salida) == os.path.normcase(iso):
            raise Fallo("El ISO nuevo no puede ser el mismo archivo que el original.")
        instalar(iso, salida)
    except Fallo as e:
        print("\nNO SE HA CREADO NADA: %s" % e)
        return 1
    except KeyboardInterrupt:
        print("\nCancelado.")
        return 1
    print("\n" + "=" * 62)
    print(" LISTO en %.0f s." % (time.time() - t0))
    print(" ISO con el mod:\n   " + salida)
    print(" Tu ISO original no se ha tocado.")
    print(" Ponlo en PCSX2 (deja solo ese ISO del Buzz en la carpeta de juegos).")
    print("=" * 62)
    return 0


if __name__ == "__main__":
    sys.exit(main())
