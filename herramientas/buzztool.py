#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
buzztool.py - Exporta e importa los textos (preguntas y respuestas) de ESPROUND.PAK
de Buzz! (PS2, version espanola). Solo usa la libreria estandar de Python 3.8+.

USO
  python buzztool.py exportar   ESPROUND.PAK  carpeta_textos
  python buzztool.py construir  ESPROUND.PAK  carpeta_textos  ESPROUND_NUEVO.PAK
  python buzztool.py buscar     ESPROUND.PAK  "texto a buscar"
  python buzztool.py verificar  ESPROUND.PAK
  (opcional en 'construir': --permitir-caracteres  para aceptar letras que el juego no usa)
  (opcional en 'construir': --permitir-media       para dejar editar preguntas con foto/video/audio)

FORMATO DEL .PAK (deducido por ingenieria inversa, no hay documentacion oficial)
  * Los .PAK y los .pkg son ZIP sin comprimir (metodo "Store").
  * Cada tabla de textos son tres archivos: NOMBRE.hdr + NOMBRE.hst (+ NOMBRE.rnd en los .pkg)
      .hdr = cabecera:  00 FF | n (BE32, numero de cadenas) | total simbolos (BE32)
                        | registros de 6 bytes: caracter (LE16) + frecuencia (BE32)
                        | 00 FE
             Los registros van ordenados por (frecuencia, caracter) ascendente. Incluyen un
             simbolo especial U+FEFE (fin de cadena) con frecuencia = n.
      .hst = texto comprimido con Huffman. Cada cadena = sus caracteres + fin de cadena,
             bits de mas peso primero, y rellenada hasta byte completo.
      El arbol de Huffman se construye con las frecuencias del .hdr (ver build_tree).
  * El .rnd (registros de 28 bytes, 14 x uint16 LE) referencia las cadenas por NUMERO, no por
    posicion en bytes, asi que cambiar la longitud de un texto no obliga a tocarlo.
    En las tablas de 5 lineas por pregunta el registro empieza: id de pregunta, media,
    0x7FFE. "media" vale 0x7FFF cuando la pregunta es solo texto y otro numero cuando
    parece depender de un archivo multimedia (foto, video o cancion). Es una deduccion:
    el id es unico y coherente entre tablas, y el 88% de las marcadas dicen "este/esta...".
  Comprobado: las 117 tablas de ESPROUND.PAK (y la tabla default) se decodifican y se
  vuelven a codificar byte a byte identicas.  Probado en PCSX2: el juego carga el ESPROUND.PAK modificado.
"""
import sys, os, io, re, struct, heapq, itertools, zipfile, unicodedata, collections

EOS = 0xFEFE
MAGIC = b'\x00\xff'
TRAILER = b'\x00\xfe'
REC = 28                      # tamano de registro del .rnd (para deducir cadenas por pregunta)
ENC = 'utf-8-sig'
TAG = ' [CON FOTO/VIDEO/AUDIO]'


class Error(Exception):
    pass


# ----------------------------------------------------------------------------- codec
def parse_hdr(hdr):
    if hdr[:2] != MAGIC or hdr[-2:] != TRAILER or (len(hdr) - 12) % 6:
        raise Error('cabecera .hdr con formato inesperado')
    n, tot = struct.unpack('>II', hdr[2:10])
    recs = [(struct.unpack('<H', hdr[o:o + 2])[0], struct.unpack('>I', hdr[o + 2:o + 6])[0])
            for o in range(10, len(hdr) - 2, 6)]
    if sum(f for _, f in recs) != tot:
        raise Error('la suma de frecuencias no coincide con el total de la cabecera')
    return n, recs


def make_hdr(strings):
    cnt = collections.Counter()
    for s in strings:
        cnt.update(ord(c) for c in s)
    cnt[EOS] = len(strings)
    recs = sorted((f, s) for s, f in cnt.items())
    body = b''.join(struct.pack('<H', s) + struct.pack('>I', f) for f, s in recs)
    return MAGIC + struct.pack('>II', len(strings), sum(cnt.values())) + body + TRAILER


def build_tree(recs):
    """Huffman con el desempate que reproduce los archivos originales:
    hojas en el orden del .hdr; entre igual frecuencia las hojas van antes que los nodos
    creados; el primer nodo extraido del monton es el hijo 0 (izquierdo)."""
    cnt = itertools.count()
    heap = [(f, next(cnt), ('L', s)) for s, f in recs]
    heapq.heapify(heap)
    inner = itertools.count(10 ** 7)
    while len(heap) > 1:
        a = heapq.heappop(heap)
        b = heapq.heappop(heap)
        heapq.heappush(heap, (a[0] + b[0], next(inner), ('N', a[2], b[2])))
    root = heap[0][2]
    codes = {}

    def walk(node, code, length):
        if node[0] == 'L':
            codes[node[1]] = (code, max(length, 1))
        else:
            walk(node[1], code << 1, length + 1)
            walk(node[2], (code << 1) | 1, length + 1)
    walk(root, 0, 0)
    return root, codes


def decode(hst, hdr):
    n, recs = parse_hdr(hdr)
    root, _ = build_tree(recs)
    out, cur, node = [], [], root
    pos = 0                     # posicion en bits
    total = len(hst) * 8
    while len(out) < n:
        if pos >= total:
            raise Error('el .hst se acaba antes de lo esperado')
        bit = (hst[pos >> 3] >> (7 - (pos & 7))) & 1
        pos += 1
        node = node[2] if bit else node[1]
        if node[0] == 'L':
            if node[1] == EOS:
                out.append(''.join(cur))
                cur = []
                pos += (-pos) % 8          # cada cadena termina en limite de byte
            else:
                cur.append(chr(node[1]))
            node = root
    if pos != total:
        raise Error('sobran datos al final del .hst')
    return out


def encode(strings, hdr):
    _, recs = parse_hdr(hdr)
    _, codes = build_tree(recs)
    out = bytearray()
    for s in strings:
        acc, nb = 0, 0
        for ch in s:
            c, l = codes[ord(ch)]
            acc = (acc << l) | c
            nb += l
        c, l = codes[EOS]
        acc = (acc << l) | c
        nb += l
        pad = (-nb) % 8
        acc <<= pad
        out += acc.to_bytes((nb + pad) // 8, 'big')
    return bytes(out)


# ----------------------------------------------------------------------------- PAK
class Table:
    def __init__(self, tid, outer_name, inner_name, stem, hdr, hst, group, media=None):
        self.tid, self.outer_name, self.inner_name, self.stem = tid, outer_name, inner_name, stem
        self.hdr, self.hst, self.group, self.media = hdr, hst, group, media
        self.strings = decode(hst, hdr)


def load_tables(pak_path):
    tables = []
    with zipfile.ZipFile(pak_path) as z:
        names = [i.filename for i in z.infolist()]
        for name in names:
            low = name.lower()
            if low.endswith('.pkg'):
                try:
                    zi = zipfile.ZipFile(io.BytesIO(z.read(name)))
                except zipfile.BadZipFile:
                    continue
                inner = [i.filename for i in zi.infolist()]
                for f in inner:
                    if f.lower().endswith('.hdr') and f[:-4] + '.hst' in inner:
                        stem = f[:-4]
                        hdr, hst = zi.read(f), zi.read(stem + '.hst')
                        rnd = zi.read(stem + '.rnd') if stem + '.rnd' in inner else b''
                        n = parse_hdr(hdr)[0]
                        g = 1
                        media = None
                        if rnd and len(rnd) % REC == 0:
                            rc = len(rnd) // REC
                            if rc and n % rc == 0:
                                g = n // rc
                                if g == 5:
                                    rr = [struct.unpack('<14H', rnd[o:o + REC]) for o in range(0, len(rnd), REC)]
                                    if all(r[2] == 0x7FFE for r in rr):
                                        media = [r[1] != 0x7FFF for r in rr]
                        tid = os.path.basename(name)[:-4] + '/' + stem
                        tables.append(Table(tid, name, f, stem, hdr, hst, g, media))
            elif low.endswith('/default.hdr') and name[:-4] + '.hst' in names:
                tables.append(Table('MENUS/default', name, None, 'default',
                                    z.read(name), z.read(name[:-4] + '.hst'), 1))
    return tables


def make_groups(tables):
    """Tablas con exactamente los mismos textos comparten archivo de edicion."""
    groups, order = {}, []
    for t in tables:
        key = (t.group, tuple(t.strings))
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(t)
    res = []
    for key in order:
        members = groups[key]
        first = members[0]
        fname = first.tid.replace('/', '__') + '.txt'
        nb = len(key[1]) // key[0]
        media = [any(m.media is not None and m.media[b] for m in members) for b in range(nb)]
        res.append((fname, key[0], list(key[1]), members, media))
    return res


# ----------------------------------------------------------------------------- texto
def write_group(path, fname, g, strings, members, media):
    k = g
    head = [
        '# Textos de Buzz! (PS2). Este archivo se aplica a %d tabla(s) del juego:' % len(members),
        '#   ' + ', '.join(t.tid for t in members),
        '# Cada bloque empieza con "### numero" y tiene EXACTAMENTE %d linea(s)%s.' % (
            k, ' (pregunta + %d respuestas; en lo visto, la 1a respuesta es la correcta)' % (k - 1)
            if k == 5 else ''),
        '# No borres ni anadas lineas, no cambies los "###". Escribe en MAYUSCULAS. Guarda como UTF-8.',
    ] + (['# Los bloques marcados [CON FOTO/VIDEO/AUDIO] parecen depender de un archivo multimedia: '
          'NO los cambies (el script no te dejara salvo que lo fuerces).'] if any(media) else []) + [
        '',
    ]
    body = []
    for i in range(0, len(strings), k):
        body.append('### %d%s' % (i // k + 1, TAG if media[i // k] else ''))
        body.extend(strings[i:i + k])
        body.append('')
    with open(os.path.join(path, fname), 'w', encoding=ENC, newline='') as f:
        f.write('\r\n'.join(head + body))


def read_group(path, fname, g, expected):
    full = os.path.join(path, fname)
    try:
        with open(full, 'r', encoding=ENC, newline='') as f:
            text = f.read()
    except UnicodeDecodeError:
        raise Error('%s: no esta guardado como UTF-8 (guardalo como UTF-8 y vuelve a intentarlo)' % fname)
    lines = text.replace('\r\n', '\n').replace('\r', '\n').split('\n')
    i, nblocks, out = 0, 0, []
    while i < len(lines) and not lines[i].startswith('### '):
        i += 1
    while i < len(lines):
        if not lines[i].startswith('### '):
            if lines[i].strip() == '':
                i += 1
                continue
            raise Error('%s, linea %d: sobra texto fuera de un bloque: %r' % (fname, i + 1, lines[i][:40]))
        nblocks += 1
        mk = re.match(r'### (\d+)( +\[[^\]]*\])? *$', lines[i])
        if not mk or int(mk.group(1)) != nblocks:
            raise Error('%s, linea %d: se esperaba "### %d" y hay %r (se borro o duplico un bloque?)'
                        % (fname, i + 1, nblocks, lines[i].strip()))
        block = lines[i + 1:i + 1 + g]
        nxt = lines[i + 1 + g] if i + 1 + g < len(lines) else ''
        if len(block) < g or any(b.startswith('### ') for b in block) or nxt != '':
            raise Error('%s, bloque %d: debe tener EXACTAMENTE %d linea(s) y despues una linea en blanco '
                        '(se borro o anadio alguna linea?)' % (fname, nblocks, g))
        out.extend(block)
        i += 2 + g
    if len(out) != expected:
        raise Error('%s: tiene %d bloques y el juego espera %d. Solo se pueden EDITAR textos, '
                    'no anadir ni quitar preguntas.' % (fname, len(out) // g, expected // g))
    return out


def allowed_chars(tables):
    s = set()
    for t in tables:
        for x in t.strings:
            s.update(x)
    return s


# ----------------------------------------------------------------------------- comandos
def cmd_exportar(pak, outdir):
    tables = load_tables(pak)
    groups = make_groups(tables)
    os.makedirs(outdir, exist_ok=True)
    idx = ['Archivos exportados de %s' % os.path.basename(pak), '']
    for fname, g, strings, members, media in groups:
        write_group(outdir, fname, g, strings, members, media)
        idx.append('%-55s %5d bloques de %d linea(s), %4d con foto/video/audio  <- %s' % (
            fname, len(strings) // g, g, sum(media), ', '.join(t.tid for t in members)))
    with open(os.path.join(outdir, 'INDICE.txt'), 'w', encoding=ENC, newline='') as f:
        f.write('\r\n'.join(idx) + '\r\n')
    print('Exportadas %d tablas del juego en %d archivos -> %s' % (len(tables), len(groups), outdir))


def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s) if not unicodedata.combining(c)).lower()


def cmd_buscar(pak, needle):
    tables = load_tables(pak)
    q = norm(needle)
    hits = 0
    for fname, g, strings, members, media in make_groups(tables):
        for i, s in enumerate(strings):
            if q in norm(s):
                hits += 1
                b, l = divmod(i, g)
                print('%s  bloque %d%s, linea %d: %s' % (fname, b + 1, TAG if media[b] else '', l + 1, s))
                if l:
                    print('      (pregunta: %s)' % strings[b * g])
                if hits >= 60:
                    print('... (mas de 60 resultados, afina la busqueda)')
                    return
    if not hits:
        print('Sin resultados.')


def cmd_verificar(pak):
    tables = load_tables(pak)
    bad = 0
    for t in tables:
        if make_hdr(t.strings) != t.hdr or encode(t.strings, t.hdr) != t.hst:
            bad += 1
            print('DIFERENTE:', t.tid)
    print('%d tablas decodificadas; recodificadas identicas: %d; distintas: %d' % (
        len(tables), len(tables) - bad, bad))
    return bad


def cmd_construir(pak, indir, outpak, force_chars=False, force_media=False):
    tables = load_tables(pak)
    groups = make_groups(tables)
    allowed = allowed_chars(tables)
    changes = {}                        # (outer_name, inner_name|None) -> (hdr, hst)
    total_edits = 0
    for fname, g, strings, members, media in groups:
        new = read_group(indir, fname, g, len(strings))
        if new == strings:
            continue
        touched = sorted({i // g + 1 for i, (a, b) in enumerate(zip(strings, new)) if a != b and media[i // g]})
        if touched and not force_media:
            raise Error('%s: has cambiado preguntas marcadas [CON FOTO/VIDEO/AUDIO] (bloques %s%s).\n'
                        '  Parecen depender de un archivo multimedia que NO cambia, asi que quedarian mal.\n'
                        '  Deshaz esos cambios, o usa --permitir-media si sabes lo que haces.'
                        % (fname, ', '.join(map(str, touched[:15])), ' ...' if len(touched) > 15 else ''))
        bad = sorted({c for s in new for c in s if c not in allowed})
        if bad and not force_chars:
            raise Error('%s usa caracteres que no aparecen en ningun texto original: %s\n'
                        '  El juego probablemente no tiene esas letras en su fuente. '
                        'Escribe en MAYUSCULAS y sin caracteres raros.' % (fname, ' '.join(map(repr, bad))))
        longest = max(len(x) for t in tables for x in t.strings)
        for i, x in enumerate(new):
            if len(x) > longest:
                print('AVISO: %s [%d.%d] mide %d caracteres (la mas larga del juego mide %d); '
                      'puede no caber en pantalla o en la memoria del juego.'
                      % (fname, i // g + 1, i % g + 1, len(x), longest))
        hdr = make_hdr(new)
        hst = encode(new, hdr)
        assert decode(hst, hdr) == new
        diffs = [i for i, (a, b) in enumerate(zip(strings, new)) if a != b]
        total_edits += len(diffs)
        print('%s: %d linea(s) cambiada(s)' % (fname, len(diffs)))
        for i in diffs[:5]:
            print('   [%d.%d] %s  ->  %s' % (i // g + 1, i % g + 1, strings[i], new[i]))
        if len(diffs) > 5:
            print('   ... y %d mas' % (len(diffs) - 5))
        for t in members:
            changes[(t.outer_name, t.inner_name)] = (hdr, hst, t.stem)
    if not changes:
        print('No hay cambios respecto al original; se copia igual.')

    def zinfo_like(src, data_len=None):
        zi = zipfile.ZipInfo(src.filename, src.date_time)
        zi.compress_type = zipfile.ZIP_STORED
        zi.external_attr = src.external_attr
        zi.internal_attr = src.internal_attr
        zi.create_system = src.create_system
        zi.comment = src.comment
        return zi

    with zipfile.ZipFile(pak) as zin, zipfile.ZipFile(outpak, 'w', zipfile.ZIP_STORED) as zout:
        for info in zin.infolist():
            name = info.filename
            data = zin.read(name)
            if name.lower().endswith('.pkg') and any(k[0] == name and k[1] for k in changes):
                zi_in = zipfile.ZipFile(io.BytesIO(data))
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, 'w', zipfile.ZIP_STORED) as zi_out:
                    for ii in zi_in.infolist():
                        d = zi_in.read(ii.filename)
                        ch = changes.get((name, ii.filename[:-4] + '.hdr'))
                        if ch and ii.filename.endswith('.hdr'):
                            d = ch[0]
                        elif ch and ii.filename.endswith('.hst'):
                            d = ch[1]
                        zi_out.writestr(zinfo_like(ii), d)
                data = buf.getvalue()
            else:
                for (on, inn), (hdr, hst, stem) in changes.items():
                    if inn is None and on == name:
                        data = hdr
                    elif inn is None and on[:-4] + '.hst' == name:
                        data = hst
            zout.writestr(zinfo_like(info), data)

    # comprobacion final: releer el resultado
    new_tables = {t.tid: t for t in load_tables(outpak)}
    old_tables = {t.tid: t for t in tables}
    assert new_tables.keys() == old_tables.keys()
    mod = sum(1 for k in new_tables if new_tables[k].strings != old_tables[k].strings)
    print('\nListo: %s (%d bytes, original %d). Tablas modificadas: %d, lineas cambiadas: %d.' % (
        outpak, os.path.getsize(outpak), os.path.getsize(pak), mod, total_edits))


def main(argv):
    try:
        sys.stdout.reconfigure(errors='replace')
    except Exception:
        pass
    try:
        if len(argv) >= 4 and argv[1] == 'exportar':
            cmd_exportar(argv[2], argv[3])
        elif len(argv) >= 5 and argv[1] == 'construir':
            cmd_construir(argv[2], argv[3], argv[4], force_chars='--permitir-caracteres' in argv,
                           force_media='--permitir-media' in argv)
        elif len(argv) >= 4 and argv[1] == 'buscar':
            cmd_buscar(argv[2], argv[3])
        elif len(argv) >= 3 and argv[1] == 'verificar':
            return 1 if cmd_verificar(argv[2]) else 0
        else:
            print(__doc__)
            return 2
    except Error as e:
        print('ERROR:', e)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
