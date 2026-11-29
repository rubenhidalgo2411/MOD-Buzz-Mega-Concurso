"""Prepara el texto de cada pregunta para que una voz sintetica lo lea bien:
   - separa los titulos en ingles (entre comillas) del resto, que va en espanol
   - deletrea siglas, cifras raras, numeros romanos, abreviaturas...
   segmentar(pregunta) -> [("es", "texto"), ("en", "texto"), ...]"""
import re

LET = {'A':'a','B':'be','C':'ce','D':'de','E':'e','F':'efe','G':'ge','H':'hache','I':'i','J':'jota','K':'ka','L':'ele',
       'M':'eme','N':'ene','O':'o','P':'pe','Q':'cu','R':'erre','S':'ese','T':'te','U':'u','V':'uve','W':'uve doble',
       'X':'equis','Y':'i griega','Z':'zeta'}
ACR_ES = {'NBA':'ene be a','UFC':'u efe ce','NHL':'ene hache ele','MVP':'eme uve pe','BBC':'be be ce','HBO':'hache be o',
          'TVE':'te uve e','LP':'ele pe','JJ':'jota jota','BZRP':'be zeta erre pe','F1':'efe uno','T20':'te veinte',
          'DC':'de ce','DJ':'di yei','USA':'u ese a','PSG':'pe ese ge','FC':'efe ce','CF':'ce efe','WNBA':'doble uve ene be a',
          'TV':'te uve','UE':'u e','NFL':'ene efe ele','MLB':'eme ele be','ATP':'a te pe','WTA':'doble uve te a',
          'MMA':'eme eme a','GP':'ge pe','AC':'a ce','OKC':'o ka ce','NYC':'ene i griega ce','EE':'e e','UU':'u u'}
ACR_EN = {'DJ':'D J','USA':'U S A','MVP':'M V P','BZRP':'B Z R P','TV':'T V','LP':'L P','NBA':'N B A'}
ROMANOS_ES = {'II':'segunda','III':'tercero','VI':'sexto','XXI':'veintiuno','IV':'cuarto','V':'quinto'}
ROMANOS_EN = {'II':'two','III':'three','IV':'four','V':'five','VI':'six'}
# Nombres/titulos que se dicen en ingles aunque no vayan entre comillas
EN_FRASES = ['TAYLOR SWIFT','BILLIE EILISH','JUSTIN BIEBER','ED SHEERAN','DUA LIPA','HARRY STYLES','LADY GAGA','BRUNO MARS',
             'KATY PERRY','MILEY CYRUS','ELTON JOHN','ARIANA GRANDE','THE WEEKND','OLIVIA RODRIGO','SABRINA CARPENTER',
             'CHAPPELL ROAN','POST MALONE','TRAVIS SCOTT','KANYE WEST','SELENA GOMEZ','MICHAEL JACKSON','CHRISTOPHER NOLAN',
             'STEVEN SPIELBERG','LEONARDO DICAPRIO','TIMOTHÉE CHALAMET','MARGOT ROBBIE','RYAN GOSLING','CILLIAN MURPHY']
EN_RE = re.compile(r'(?<![A-ZÁÉÍÓÚÑ])(' + '|'.join(sorted(map(re.escape, EN_FRASES), key=len, reverse=True)) + r')(?![A-ZÁÉÍÓÚÑ])')
# Entre comillas pero en espanol (o que suenan igual en espanol)
SP_SOLO = {'ALLEGRO','AMANECER','ARCADE','ARCANE','BAILANDO','BERLÍN','BICHOTA','BOLERO','BUDAPEST','CALMA','CANELO',
           'CARMEN','CARMINA BURANA','CAZAFANTASMAS','CHERNOBYL','COCO','CREPÚSCULO','DESPACITO','DÁKITI','DIVERXO',
           'ELLA BAILA SOLA','FARIÑA','GASOLINA','HAWÁI','HIERRO','INTERESTELAR','INTOCABLES','ISABEL','LUPIN','MALAMENTE',
           'MIÉRCOLES','MOTOMAMI','NAIROBI','NARCOS','NARUTO','OJITOS LINDOS','PATRIA','PEPAS','PIANO','POCOYÓ','ROMA',
           'SALVADOS','SEÑORITA','SHOGUN','SOFIA','TIBURÓN','TOKIO','TRAVESURAS','TUSA','VIKINGOS','VIOLETTA','X',
           'ZITTI E BUONI','AMAR PELOS DOIS','PASAPALABRA','SUPERVIVIENTES','AVATAR','DRAGON BALL','PEPPA PIG','TOY STORY',
           'BRIDGERTON','HANNAH MONTANA','ROCKETMAN',
           # titulos en espanol que antes se leian con acento ingles
           'CIUDADES DE PAPEL','CONCIERTO DE ARANJUEZ','CUARTO MILENIO','DANZA KUDURO','DOLOR Y GLORIA','GAMBITO DE DAMA',
           'HORA DE AVENTURAS','JUEGO DE TRONOS','NO SE HABLA DE BRUNO','PHINEAS Y FERB','PLANETA TIERRA','RICK Y MORTY',
           'TOM Y JERRY','TU CARA ME SUENA','MASTERCHEF','VELVET'}
ES_FUNC = {'EL','LA','LOS','LAS','DEL','UN','UNA','CON','SIN','POR','PARA','SU','SUS','MI','YO','TÚ','QUE','ENTRE','TODO',
           'TODA','TODAS','SOBRE','ESA','ESE','NI','VOY','SOY','ES','DE','Y','AL','EN'}

def es_ingles(seg):
    s = seg.strip().upper()
    if s in SP_SOLO: return False
    if re.fullmatch(r'[\d\s.,]+', s): return False
    if re.search(r'[ÁÉÍÓÚÑ¡¿]', s): return False
    toks = re.findall(r"[A-ZÁÉÍÓÚÑ']+", s)
    if any(t in ES_FUNC for t in toks): return False
    return True

def _letras(m): return LET[m.group(1)] + ' '

UNI = ['cero','uno','dos','tres','cuatro','cinco','seis','siete','ocho','nueve','diez','once','doce','trece','catorce',
       'quince','dieciséis','diecisiete','dieciocho','diecinueve','veinte','veintiuno','veintidós','veintitrés',
       'veinticuatro','veinticinco','veintiséis','veintisiete','veintiocho','veintinueve']
DEC = ['','','','treinta','cuarenta','cincuenta','sesenta','setenta','ochenta','noventa']
CEN = ['','ciento','doscientos','trescientos','cuatrocientos','quinientos','seiscientos','setecientos','ochocientos','novecientos']

def _menos_mil(n):
    if n == 0: return ''
    if n == 100: return 'cien'
    c, r = divmod(n, 100); out = []
    if c: out.append(CEN[c])
    if r:
        if r < 30: out.append(UNI[r])
        else:
            d, u = divmod(r, 10); out.append(DEC[d] + (' y ' + UNI[u] if u else ''))
    return ' '.join(out)

def anio_a_palabras(n):
    m, r = divmod(n, 1000)
    pre = 'mil' if m == 1 else 'dos mil'
    return (pre + ' ' + _menos_mil(r)).strip()

def norm_es(s):
    s = re.sub(r'\b(1\d{3}|20\d{2})\b', lambda m: anio_a_palabras(int(m.group(1))), s)
    s = s.replace('EE. UU.', 'Estados Unidos').replace('EE.UU.', 'Estados Unidos')
    s = s.replace('U.S.A.', 'u ese a').replace('E.T.', 'e te').replace('F.C.', 'efe ce')
    s = s.replace('DISNEY+', 'Disney plus').replace('MOVISTAR+', 'Movistar plus').replace('K-POP', 'kei pop')
    s = s.replace('MÅNS', 'Mons').replace('&', ' y ').replace('%', ' por ciento').replace('AC/DC', 'a ce de ce')
    for k in ('FELIPE', 'ISABEL', 'JORGE', 'JUAN CARLOS', 'ALFONSO', 'CARLOS', 'SIGLO'):
        s = re.sub(r'\b' + k + r' ([IVX]+)\b', lambda m: k + ' ' + ROMANOS_ES.get(m.group(1), m.group(1)), s)
    s = re.sub(r'(\d)\s*M\b', r'\1 metros', s)                       # 400 M VALLAS
    s = re.sub(r'(\d+),(\d+)', r'\1 coma \2', s)                      # 45,94
    s = re.sub(r'\b(\d+)-(\d+)\b', r'\1 a \2', s)                     # 1-0
    s = re.sub(r'\bVOL\.\s*', ' volumen ', s)
    s = re.sub(r'\bMR\.', ' mister', s)
    s = s.replace('APT.', 'apartamento')
    s = re.sub(r'\b[A-Z0-9]{2,5}\b', lambda m: ACR_ES.get(m.group(0), m.group(0)), s)
    s = re.sub(r'\b([A-Z])\.', _letras, s)                            # iniciales: J. A.
    s = s.replace('(', ', ').replace(')', ',').replace('"', '').replace('“', '').replace('”', '')
    s = s.replace('-', ' ').replace('/', ' ')
    return _limpia(s)

def norm_en(s):
    s = s.replace('U.S.A.', 'U S A').replace('E.T.', 'E T').replace('APT.', 'apartment')
    s = re.sub(r'\bVOL\.\s*', ' volume ', s)
    s = re.sub(r'\bMR\.', ' mister', s)
    s = re.sub(r'\b[IVX]+\b', lambda m: ROMANOS_EN.get(m.group(0), m.group(0)), s)
    s = re.sub(r'\b[A-Z]{2,4}\b', lambda m: ACR_EN.get(m.group(0), m.group(0)), s)
    s = s.replace('(', ', ').replace(')', ',').replace('"', '').replace('“', '').replace('”', '').replace('-', ' ')
    s = s.replace('.', '')
    return _limpia(s)

def _limpia(s):
    s = re.sub(r'\s+', ' ', s).strip().lower()
    s = re.sub(r'\s*,\s*,+', ',', s)
    s = re.sub(r',\s*([?!.])', r'\1', s)
    s = re.sub(r'^[,\s]+', '', s)
    return s

def segmentar(q):
    q = q.strip()
    partes = []                                   # (idioma, texto crudo)
    for i, trozo in enumerate(re.split(r'"([^"]*)"', q)):
        if not trozo.strip(): continue
        if i % 2 == 1:
            partes.append(('en' if es_ingles(trozo) else 'es', trozo))
        else:
            pos = 0
            for m in EN_RE.finditer(trozo):
                if m.start() > pos: partes.append(('es', trozo[pos:m.start()]))
                partes.append(('en', m.group(1))); pos = m.end()
            if pos < len(trozo): partes.append(('es', trozo[pos:]))
    out = []
    for lang, t in partes:
        t2 = norm_en(t) if lang == 'en' else norm_es(t)
        if not re.search(r'[a-z0-9áéíóúñü]', t2):               # solo signos: pegar al trozo anterior
            if out: out[-1] = (out[-1][0], out[-1][1] + t2)
            continue
        if out and out[-1][0] == lang: out[-1] = (lang, out[-1][1] + ' ' + t2)
        else: out.append((lang, t2))
    k = 1
    while k < len(out) - 1:
        if out[k][0] == 'es' and out[k-1][0] == 'en' and out[k+1][0] == 'en' and len(out[k][1]) < 8:
            out[k-1:k+2] = [('es', out[k-1][1] + ' ' + out[k][1] + ' ' + out[k+1][1])]
        else:
            k += 1
    # primera letra en mayuscula y signos de apertura
    res = []
    for lang, t in out:
        t = re.sub(r'\s+([?!,.])', r'\1', t).strip()
        res.append((lang, t))
    if res and q.startswith('¿') and not res[0][1].startswith('¿'):
        res[0] = (res[0][0], '¿' + res[0][1])
    if res:
        res[0] = (res[0][0], res[0][1][:1].upper() + res[0][1][1:] if not res[0][1].startswith('¿') else '¿' + res[0][1][1:2].upper() + res[0][1][2:])
    return res
