"""
Proyecto final - Organización de Lenguajes y Compiladores 2
Generador de código de 3 direcciones (if/else, while, do-while, and/or/not,
operaciones aritméticas) con caja de entrada, validación, botón de generar y
tabla de representación en CUÁDRUPLOS o TRIPLES (a elección).

Ejecutar:  python proyecto_final.py

Lenguaje de entrada (ejemplo):
    a = 10;
    if (a > 3 and not (a == 5)) { b = a + 1; } else { b = 0; }
    while (a > 0 or b < 5) { a = a - 1; }
    do { b = b + 1; } while (b < 10 and not a == 3);

Operadores: + - * / %   < > <= >= == !=   and or not  (también && || !)
"""
import re


# ----------------------------------------------------------------------
# Errores
# ----------------------------------------------------------------------
class Pos(int):
    """Número de línea que además recuerda la columna."""
    def __new__(cls, line, col):
        obj = super().__new__(cls, line)
        obj.col = col
        return obj


class CompilerError(Exception):
    def __init__(self, msg, line=None):
        self.msg = msg
        self.line = line
        self.kind = ""  # Léxico, Sintáctico o Semántico
        super().__init__(msg)

    @property
    def col(self):
        return getattr(self.line, "col", None)

    def __str__(self):
        texto = f"Error {self.kind.lower()}" if self.kind else "Error"
        if self.line:
            texto += f" (línea {int(self.line)}"
            texto += f", columna {self.col})" if self.col else ")"
        return f"{texto}: {self.msg}"


# ----------------------------------------------------------------------
# Analizador léxico
# ----------------------------------------------------------------------
KEYWORDS = {"if", "else", "while", "do", "and", "or", "not"}
TOKEN_RE = re.compile(
    r"""
    (?P<COMMENT>//[^\n]*|\#[^\n]*)
  | (?P<NUM>\d+(?:\.\d+)?)
  | (?P<ID>[A-Za-z_][A-Za-z_0-9]*)
  | (?P<OP>==|!=|<=|>=|&&|\|\||[+\-*/%()<>{}=;!])
  | (?P<NL>\n)
  | (?P<WS>[ \t\r]+)
  | (?P<BAD>.)
    """,
    re.VERBOSE,
)


def tokenize(src):
    tokens, nline, inicio = [], 1, 0
    for m in TOKEN_RE.finditer(src):
        kind, val = m.lastgroup, m.group()
        line = Pos(nline, m.start() - inicio + 1)
        if kind == "NL":
            nline, inicio = nline + 1, m.end()
        elif kind in ("WS", "COMMENT"):
            continue
        elif kind == "BAD":
            raise CompilerError(f"Carácter no válido '{val}'", line)
        elif kind == "ID" and val.lower() in KEYWORDS:
            tokens.append(("KW", val.lower(), line))
        elif kind == "OP" and val in ("&&", "||", "!"):
            tokens.append(("KW", {"&&": "and", "||": "or", "!": "not"}[val], line))
        else:
            tokens.append((kind, val, line))
    tokens.append(("EOF", "", Pos(nline, len(src) - inicio + 1)))
    return tokens


# ----------------------------------------------------------------------
# Analizador sintáctico (descenso recursivo)
#   expr  -> or
#   or    -> and ('or' and)*
#   and   -> not ('and' not)*
#   not   -> 'not' not | rel
#   rel   -> arit [(< > <= >= == !=) arit]
#   arit  -> term (('+'|'-') term)*
#   term  -> unary (('*'|'/'|'%') unary)*
#   unary -> '-' unary | primary
# ----------------------------------------------------------------------
REL_OPS = {"<", ">", "<=", ">=", "==", "!="}


class Parser:
    def __init__(self, tokens):
        self.t = tokens
        self.i = 0

    def peek(self):
        return self.t[self.i]

    def next(self):
        tok = self.t[self.i]
        self.i += 1
        return tok

    def is_(self, value):
        k, v, _ = self.peek()
        return k in ("OP", "KW") and v == value

    def expect(self, value):
        k, v, line = self.peek()
        if k in ("OP", "KW") and v == value:
            return self.next()
        found = "fin del código" if k == "EOF" else f"'{v}'"
        raise CompilerError(f"Se esperaba '{value}' y se encontró {found}", line)

    # ---- sentencias ----
    def program(self):
        stmts = []
        while self.peek()[0] != "EOF":
            stmts.append(self.statement())
        return stmts

    def block(self):
        if self.is_("{"):
            self.next()
            stmts = []
            while not self.is_("}"):
                if self.peek()[0] == "EOF":
                    raise CompilerError("Falta cerrar el bloque con '}'", self.peek()[2])
                stmts.append(self.statement())
            self.next()
            return stmts
        return [self.statement()]

    def statement(self):
        k, v, line = self.peek()
        if k == "ID":
            self.next()
            self.expect("=")
            e = self.expr()
            self.expect(";")
            return ("assign", v, e, line)
        if k == "KW" and v == "if":
            self.next()
            self.expect("(")
            cond = self.expr()
            self.expect(")")
            then = self.block()
            els = None
            if self.is_("else"):
                self.next()
                els = self.block()
            return ("if", cond, then, els, line)
        if k == "KW" and v == "while":
            self.next()
            self.expect("(")
            cond = self.expr()
            self.expect(")")
            return ("while", cond, self.block(), line)
        if k == "KW" and v == "do":
            self.next()
            body = self.block()
            self.expect("while")
            self.expect("(")
            cond = self.expr()
            self.expect(")")
            self.expect(";")
            return ("do", body, cond, line)
        found = "fin del código" if k == "EOF" else f"'{v}'"
        raise CompilerError(f"Sentencia no válida, se encontró {found}", line)

    # ---- expresiones ----
    def expr(self):
        return self.or_()

    def or_(self):
        n = self.and_()
        while self.is_("or"):
            self.next()
            n = ("or", n, self.and_())
        return n

    def and_(self):
        n = self.not_()
        while self.is_("and"):
            self.next()
            n = ("and", n, self.not_())
        return n

    def not_(self):
        if self.is_("not"):
            self.next()
            return ("not", self.not_())
        return self.rel()

    def rel(self):
        n = self.arit()
        k, v, line = self.peek()
        if k == "OP" and v in REL_OPS:
            self.next()
            n = ("rel", v, n, self.arit(), line)
        return n

    def arit(self):
        n = self.term()
        while self.peek()[0] == "OP" and self.peek()[1] in "+-":
            _, op, line = self.next()
            n = ("bin", op, n, self.term(), line)
        return n

    def term(self):
        n = self.unary()
        while self.peek()[0] == "OP" and self.peek()[1] in ("*", "/", "%"):
            _, op, line = self.next()
            n = ("bin", op, n, self.unary(), line)
        return n

    def unary(self):
        if self.is_("-"):
            self.next()
            return ("neg", self.unary())
        return self.primary()

    def primary(self):
        k, v, line = self.peek()
        if k == "NUM":
            self.next()
            return ("num", v)
        if k == "ID":
            self.next()
            return ("var", v, line)
        if k == "OP" and v == "(":
            self.next()
            e = self.expr()
            self.expect(")")
            return e
        found = "fin del código" if k == "EOF" else f"'{v}'"
        raise CompilerError(f"Se esperaba un número, variable o '(' y se encontró {found}", line)


# ----------------------------------------------------------------------
# Validación semántica
# ----------------------------------------------------------------------
RESERVED_NAME = re.compile(r"^(t\d+|L\d+)$")  # nombres que usa el generador


def check_expr(n, defined):
    """Devuelve 'num' o 'bool' y lanza CompilerError si hay problemas."""
    t = n[0]
    if t == "num":
        return "num"
    if t == "var":
        if n[1] not in defined:
            raise CompilerError(f"La variable '{n[1]}' se usa sin haber sido asignada", n[2])
        return "num"
    if t == "neg":
        if check_expr(n[1], defined) == "bool":
            raise CompilerError("No se puede aplicar '-' a una expresión lógica")
        return "num"
    if t == "bin":
        _, op, l, r, line = n
        if check_expr(l, defined) == "bool" or check_expr(r, defined) == "bool":
            raise CompilerError(f"El operador '{op}' no admite expresiones lógicas", line)
        if op in ("/", "%") and r[0] == "num" and float(r[1]) == 0:
            raise CompilerError("División entre cero", line)
        return "num"
    if t == "rel":
        _, op, l, r, line = n
        if check_expr(l, defined) == "bool" or check_expr(r, defined) == "bool":
            raise CompilerError(f"El operador '{op}' compara solo valores numéricos", line)
        return "bool"
    if t in ("and", "or"):
        check_expr(n[1], defined)
        check_expr(n[2], defined)
        return "bool"
    if t == "not":
        check_expr(n[1], defined)
        return "bool"
    raise CompilerError("Expresión desconocida")


def check_stmts(stmts, defined):
    for s in stmts:
        try:
            if s[0] == "assign":
                if RESERVED_NAME.match(s[1]):
                    raise CompilerError(
                        f"'{s[1]}' es un nombre reservado para temporales/etiquetas", s[3])
                check_expr(s[2], defined)
                defined.add(s[1])
            elif s[0] == "if":
                check_expr(s[1], defined)
                check_stmts(s[2], defined)
                if s[3] is not None:
                    check_stmts(s[3], defined)
            elif s[0] == "while":
                check_expr(s[1], defined)
                check_stmts(s[2], defined)
            elif s[0] == "do":
                check_stmts(s[1], defined)
                check_expr(s[2], defined)
        except CompilerError as e:
            if e.line is None:
                e.line = s[-1]
            raise


# ----------------------------------------------------------------------
# Generador de código de 3 direcciones
#
# Cada instrucción se guarda como tupla (así se puede mostrar como texto,
# como cuádruplos o como triples):
#   ('bin',  res, a, op, b)    res = a op b        Asignación binaria
#   ('neg',  res, a)           res = - a           Asignación unaria
#   ('copy', res, a)           res = a             Copia
#   ('goto', L)                goto L              Salto incondicional
#   ('if',   a, rel, b, L)     if a rel b goto L   Salto condicional
#   ('label', L)               L:                  Etiqueta
# ----------------------------------------------------------------------
DESCRIPCION = {
    "bin": "Asignación binaria",
    "neg": "Asignación unaria",
    "copy": "Copia",
    "goto": "Salto incondicional",
    "if": "Salto condicional",
    "label": "Etiqueta",
}


class CodeGen:
    def __init__(self):
        self.code = []
        self.ntemp = 0
        self.nlabel = 0

    def temp(self):
        self.ntemp += 1
        return f"t{self.ntemp}"

    def label(self):
        self.nlabel += 1
        return f"L{self.nlabel}"

    def emit(self, *ins):
        self.code.append(ins)

    def place(self, lab):
        self.code.append(("label", lab))

    # ---- expresiones con valor ----
    def expr(self, n):
        t = n[0]
        if t in ("num", "var"):
            return n[1]
        if t == "neg":
            a = self.expr(n[1])
            tmp = self.temp()
            self.emit("neg", tmp, a)
            return tmp
        if t == "bin":
            a = self.expr(n[2])
            b = self.expr(n[3])
            tmp = self.temp()
            self.emit("bin", tmp, a, n[1], b)
            return tmp
        # Expresión lógica usada como valor: produce 1 o 0
        lt, lf, lend = self.label(), self.label(), self.label()
        tmp = self.temp()
        self.cond(n, lt, lf)
        self.place(lt)
        self.emit("copy", tmp, "1")
        self.emit("goto", lend)
        self.place(lf)
        self.emit("copy", tmp, "0")
        self.place(lend)
        return tmp

    # ---- condiciones con cortocircuito (saltos) ----
    def cond(self, n, lt, lf):
        t = n[0]
        if t == "and":
            mid = self.label()
            self.cond(n[1], mid, lf)
            self.place(mid)
            self.cond(n[2], lt, lf)
        elif t == "or":
            mid = self.label()
            self.cond(n[1], lt, mid)
            self.place(mid)
            self.cond(n[2], lt, lf)
        elif t == "not":
            self.cond(n[1], lf, lt)
        elif t == "rel":
            a = self.expr(n[2])
            b = self.expr(n[3])
            self.emit("if", a, n[1], b, lt)
            self.emit("goto", lf)
        else:  # valor numérico: distinto de cero es verdadero
            v = self.expr(n)
            self.emit("if", v, "!=", "0", lt)
            self.emit("goto", lf)

    # ---- sentencias ----
    def stmts(self, lst):
        for s in lst:
            self.stmt(s)

    def stmt(self, s):
        k = s[0]
        if k == "assign":
            v = self.expr(s[2])
            self.emit("copy", s[1], v)
        elif k == "if":
            lt, lf = self.label(), self.label()
            self.cond(s[1], lt, lf)
            self.place(lt)
            self.stmts(s[2])
            if s[3] is not None:
                lend = self.label()
                self.emit("goto", lend)
                self.place(lf)
                self.stmts(s[3])
                self.place(lend)
            else:
                self.place(lf)
        elif k == "while":
            lstart, lbody, lend = self.label(), self.label(), self.label()
            self.place(lstart)
            self.cond(s[1], lbody, lend)
            self.place(lbody)
            self.stmts(s[2])
            self.emit("goto", lstart)
            self.place(lend)
        elif k == "do":
            lbody, lend = self.label(), self.label()
            self.place(lbody)
            self.stmts(s[1])
            self.cond(s[2], lbody, lend)
            self.place(lend)


def _target(ins):
    """Etiqueta a la que salta una instrucción (o None)."""
    if ins[0] == "goto":
        return ins[1]
    if ins[0] == "if":
        return ins[4]
    return None


def optimize(code, log=None):
    """Quita 'goto X' seguido de 'X:' y etiquetas que nadie usa.
    Si se pasa 'log', anota ahí cada cambio realizado."""
    log = [] if log is None else log
    changed = True
    while changed:
        changed = False
        out, i = [], 0
        while i < len(code):
            if (code[i][0] == "goto" and i + 1 < len(code)
                    and code[i + 1] == ("label", code[i][1])):
                log.append(f"Se eliminó 'goto {code[i][1]}': la etiqueta "
                           f"{code[i][1]} está en la línea siguiente.")
                i += 1
                changed = True
                continue
            out.append(code[i])
            i += 1
        code = out
        used = {_target(ins) for ins in code if _target(ins)}
        out = []
        for ins in code:
            if ins[0] == "label" and ins[1] not in used:
                log.append(f"Se eliminó la etiqueta '{ins[1]}': ningún salto la usa.")
                changed = True
            else:
                out.append(ins)
        code = out
    return code


def renumber(code):
    """Renombra las etiquetas a L1, L2, ... en orden de aparición."""
    mapping = {}
    for ins in code:
        if ins[0] == "label":
            mapping[ins[1]] = f"L{len(mapping) + 1}"
    out = []
    for ins in code:
        if ins[0] == "label":
            out.append(("label", mapping[ins[1]]))
        elif ins[0] == "goto":
            out.append(("goto", mapping[ins[1]]))
        elif ins[0] == "if":
            out.append(("if", ins[1], ins[2], ins[3], mapping[ins[4]]))
        else:
            out.append(ins)
    return out


def tipo_de(n, tipos):
    t = n[0]
    if t == "num":
        return "real" if "." in n[1] else "entero"
    if t == "var":
        return tipos.get(n[1], "entero")
    if t == "neg":
        return tipo_de(n[1], tipos)
    if t == "bin":
        ambos = (tipo_de(n[2], tipos), tipo_de(n[3], tipos))
        return "real" if "real" in ambos else "entero"
    return "lógico"


def symbol_table(ast):
    """Filas (nombre, tipo, primera línea, cantidad de asignaciones)."""
    tipos, info = {}, {}

    def recorrer(stmts):
        for s in stmts:
            if s[0] == "assign":
                tipo = tipo_de(s[2], tipos)
                tipos[s[1]] = tipo
                dato = info.setdefault(s[1], {"tipos": [], "linea": int(s[3]), "n": 0})
                if tipo not in dato["tipos"]:
                    dato["tipos"].append(tipo)
                dato["n"] += 1
            elif s[0] == "if":
                recorrer(s[2])
                recorrer(s[3] or [])
            elif s[0] == "while":
                recorrer(s[2])
            elif s[0] == "do":
                recorrer(s[1])

    recorrer(ast)
    return [(i, nombre, " / ".join(d["tipos"]), d["linea"], d["n"])
            for i, (nombre, d) in enumerate(info.items())]


def compile_source(source):
    """Devuelve código final, código sin optimizar, registro y símbolos."""
    if not source.strip():
        raise CompilerError("La caja de entrada está vacía")
    fase = "Léxico"
    try:
        tokens = tokenize(source)
        fase = "Sintáctico"
        ast = Parser(tokens).program()
        fase = "Semántico"
        check_stmts(ast, set())
    except CompilerError as e:
        e.kind = fase
        raise
    gen = CodeGen()
    gen.stmts(ast)
    log = []
    optimizado = optimize(gen.code, log)
    viejas = [ins[1] for ins in optimizado if ins[0] == "label"]
    cambios = [f"{v} → L{i}" for i, v in enumerate(viejas, 1) if v != f"L{i}"]
    if cambios:
        log.append("Se renumeraron etiquetas: " + ", ".join(cambios) + ".")
    return {"code": renumber(optimizado), "original": gen.code,
            "log": log, "simbolos": symbol_table(ast)}


def generate_ir(source):
    """Valida el código fuente y devuelve la lista de instrucciones de 3 direcciones."""
    return compile_source(source)["code"]


def resumen(res):
    antes, despues = len(res["original"]), len(res["code"])
    quitadas = antes - despues
    pct = round(100 * quitadas / antes) if antes else 0
    return f"Instrucciones: {antes} → {despues} ({quitadas} eliminadas, {pct}%)"


# ----------------------------------------------------------------------
# Representaciones: texto, cuádruplos y triples
# ----------------------------------------------------------------------
def ins_to_text(ins):
    k = ins[0]
    if k == "bin":
        return f"{ins[1]} = {ins[2]} {ins[3]} {ins[4]}"
    if k == "neg":
        return f"{ins[1]} = - {ins[2]}"
    if k == "copy":
        return f"{ins[1]} = {ins[2]}"
    if k == "goto":
        return f"goto {ins[1]}"
    if k == "if":
        return f"if {ins[1]} {ins[2]} {ins[3]} goto {ins[4]}"
    return f"{ins[1]}:"


def to_text(code):
    return "\n".join(ins_to_text(i) if i[0] == "label" else "    " + ins_to_text(i)
                     for i in code)


QUAD_HEADERS = ("#", "op", "arg1", "arg2", "resultado", "descripción")
TRIPLE_HEADERS = ("#", "op", "arg1", "arg2", "descripción")


def to_quads(code):
    """Cuádruplos: (op, arg1, arg2, resultado). El resultado es un nombre explícito."""
    rows = []
    for n, ins in enumerate(code):
        k = ins[0]
        if k == "bin":
            row = (ins[3], ins[2], ins[4], ins[1])
        elif k == "neg":
            row = ("neg", ins[2], "", ins[1])
        elif k == "copy":
            row = ("=", ins[2], "", ins[1])
        elif k == "goto":
            row = ("goto", "", "", ins[1])
        elif k == "if":
            row = ("if" + ins[2], ins[1], ins[3], ins[4])
        else:
            row = ("label", "", "", ins[1])
        rows.append((n,) + row + (DESCRIPCION[k],))
    return rows


def to_triples(code):
    """Triples: (op, arg1, arg2). El resultado se identifica por la posición (n).

    - Un temporal generado por una operación se reemplaza por la referencia (n).
    - Un salto condicional necesita 3 datos (condición + destino), por eso se
      usa un triple para la comparación y otro 'if' que referencia a ese triple
      y trae la etiqueta destino.
    """
    rows, tmap = [], {}

    def ref(x):
        return tmap.get(x, x)

    def add(op, a1, a2, desc):
        rows.append((len(rows), op, a1, a2, desc))
        return len(rows) - 1

    for ins in code:
        k = ins[0]
        if k == "bin":
            i = add(ins[3], ref(ins[2]), ref(ins[4]), DESCRIPCION[k])
            tmap[ins[1]] = f"({i})"
        elif k == "neg":
            i = add("neg", ref(ins[2]), "", DESCRIPCION[k])
            tmap[ins[1]] = f"({i})"
        elif k == "copy":
            add("=", ins[1], ref(ins[2]), DESCRIPCION[k])
        elif k == "goto":
            add("goto", ins[1], "", DESCRIPCION[k])
        elif k == "if":
            i = add(ins[2], ref(ins[1]), ref(ins[3]), "Comparación")
            add("if", f"({i})", ins[4], DESCRIPCION[k])
        else:
            add("label", ins[1], "", DESCRIPCION[k])
    return rows


INDIRECT_HEADERS = ("#", "apuntador", "op", "arg1", "arg2", "descripción")
SYMBOL_HEADERS = ("#", "nombre", "tipo", "primera línea", "asignaciones")


def to_indirect(code):
    """Triples indirectos: lista de apuntadores (35, 36, ...) hacia cada triple."""
    return [(35 + i, f"({t[0]})") + t[1:] for i, t in enumerate(to_triples(code))]


def format_table(headers, rows):
    """Tabla alineada en texto (para guardar en archivo)."""
    data = [headers] + [tuple(str(c) for c in r) for r in rows]
    widths = [max(len(str(r[c])) for r in data) for c in range(len(headers))]
    line = "+" + "+".join("-" * (w + 2) for w in widths) + "+"
    out = [line]
    for idx, r in enumerate(data):
        out.append("| " + " | ".join(str(c).ljust(w) for c, w in zip(r, widths)) + " |")
        if idx == 0:
            out.append(line)
    out.append(line)
    return "\n".join(out)


def generate(source):
    """Compatibilidad: devuelve el código de 3 direcciones como texto."""
    return to_text(generate_ir(source))


# ----------------------------------------------------------------------
# Interfaz gráfica
# ----------------------------------------------------------------------
EJEMPLO = """a = 10;
b = 3;
c = (a + b) * 2 - 4 / 2;

if (a > b and not (c < 5)) {
    x = a + b;
} else {
    x = a - b;
}

while (a > 0 or b < 10) {
    a = a - 1;
    b = b + 1;
}

do {
    c = c - 1;
} while (c > 0 and not (a == 3));
"""


# Ejemplos del combobox (basados en el PDF "Código de tres direcciones").
# Toda variable se asigna antes de usarse para pasar la validación.
EJEMPLOS = {
    "Completo (todo junto)": EJEMPLO,
    "Aritmética: precedencia": """a = 2;
b = 3;
c = 4;
d = 5;
y = a * b + c * d;
x = a + b * c;
""",
    "Aritmética: paréntesis y unario": """a = 5;
b = 3;
c = 10;
d = 4;
x = -a + b * (c - d);
z = (a + b) * (c - d) / b;
""",
    "Aritmética: asociatividad y módulo": """a = 20;
b = 6;
c = 3;
x = a - b - c;
r = a % b;
""",
    "Condicional: if": """a = 8;
m = 0;
if (a > 5) {
    m = a;
}
""",
    "Condicional: if / else": """a = 3;
b = 7;
if (a > b) {
    m = a;
} else {
    m = b;
}
""",
    "Condicional: if anidado": """nota = 75;
r = 0;
if (nota >= 61) {
    if (nota >= 90) {
        r = 2;
    } else {
        r = 1;
    }
} else {
    r = 0;
}
""",
    "Lógicos: AND (cortocircuito)": """a = 1;
b = 2;
c = 3;
d = 4;
x = 0;
if (a < b and c < d) {
    x = 1;
}
""",
    "Lógicos: OR (cortocircuito)": """a = 1;
b = 2;
c = 3;
d = 4;
if (a < b or c < d) {
    x = 1;
} else {
    x = 0;
}
""",
    "Lógicos: NOT": """a = 5;
b = 10;
if (not (a == b)) {
    x = 1;
} else {
    x = 0;
}
""",
    "Lógicos: AND, OR y NOT combinados": """a = 4;
b = 9;
c = 0;
if ((a < b and not (c > 0)) or b == 0) {
    c = a + b;
} else {
    c = a - b;
}
""",
    "Ciclo: while": """i = 0;
s = 0;
while (i < 10) {
    s = s + i;
    i = i + 1;
}
""",
    "Ciclo: while con condición lógica": """i = 0;
s = 0;
while (i < 10 and not (s > 20)) {
    s = s + i;
    i = i + 1;
}
""",
    "Ciclo: do-while": """i = 0;
s = 0;
do {
    s = s + i;
    i = i + 1;
} while (i < 10);
""",
    "Ciclo: while con if / else dentro": """i = 1;
pares = 0;
impares = 0;
while (i <= 10) {
    if (i % 2 == 0) {
        pares = pares + i;
    } else {
        impares = impares + i;
    }
    i = i + 1;
}
""",
    "Ciclos anidados: do-while y while": """i = 1;
total = 0;
do {
    j = 1;
    while (j <= 3) {
        total = total + i * j;
        j = j + 1;
    }
    i = i + 1;
} while (i <= 3 or total < 10);
""",
    "Error: variable sin asignar": """a = 5;
b = a + z;
""",
    "Error: falta punto y coma": """a = 5
b = a + 1;
""",
    "Error: división entre cero": """a = 10;
b = a / 0;
""",
}


def main():
    import tkinter as tk
    from tkinter import ttk, scrolledtext, filedialog, messagebox

    root = tk.Tk()
    root.title("Generador de código de 3 direcciones - OLC2")
    root.geometry("1150x780")

    frame = ttk.Frame(root, padding=8)
    frame.pack(fill="both", expand=True)
    frame.columnconfigure(0, weight=1)
    frame.columnconfigure(1, weight=1)
    frame.rowconfigure(1, weight=2)
    frame.rowconfigure(4, weight=3)

    ttk.Label(frame, text="Caja de entrada (código fuente)",
              font=("Segoe UI", 10, "bold")).grid(row=0, column=0, sticky="w")
    ttk.Label(frame, text="Código de 3 direcciones",
              font=("Segoe UI", 10, "bold")).grid(row=0, column=1, sticky="w", padx=(8, 0))

    entrada = scrolledtext.ScrolledText(frame, font=("Consolas", 11), undo=True, wrap="none")
    entrada.grid(row=1, column=0, sticky="nsew")
    entrada.insert("1.0", EJEMPLO)
    entrada.tag_config("error", background="#ffd6d6")

    salida = scrolledtext.ScrolledText(frame, font=("Consolas", 11), state="disabled",
                                       background="#f4f4f4", wrap="none")
    salida.grid(row=1, column=1, sticky="nsew", padx=(8, 0))

    # ---- botones ----
    botones = ttk.Frame(frame)
    botones.grid(row=2, column=0, columnspan=2, sticky="w", pady=(8, 4))

    # ---- selector de representación + tabla ----
    modo = tk.StringVar(value="cuadruplos")
    sel = ttk.Frame(frame)
    sel.grid(row=3, column=0, columnspan=2, sticky="w", pady=(6, 2))
    ttk.Label(sel, text="Tabla de representación:",
              font=("Segoe UI", 10, "bold")).pack(side="left")

    tabla_frame = ttk.Frame(frame)
    tabla_frame.grid(row=4, column=0, columnspan=2, sticky="nsew")
    tabla_frame.rowconfigure(0, weight=1)
    tabla_frame.columnconfigure(0, weight=1)
    tree = ttk.Treeview(tabla_frame, show="headings")
    tree.grid(row=0, column=0, sticky="nsew")
    sb = ttk.Scrollbar(tabla_frame, orient="vertical", command=tree.yview)
    sb.grid(row=0, column=1, sticky="ns")
    tree.configure(yscrollcommand=sb.set)
    tree.tag_configure("label", background="#e8f0fe")
    tree.tag_configure("salto", background="#fff4e0")

    estado = tk.StringVar(value="Escribe el código y presiona «Generar código».")
    lbl = ttk.Label(frame, textvariable=estado)
    lbl.grid(row=5, column=0, columnspan=2, sticky="w", pady=(6, 0))

    VACIO = {"code": [], "original": [], "log": [], "simbolos": []}
    ultimo = dict(VACIO)  # última generación válida
    NOMBRES = {"cuadruplos": "Cuádruplos", "triples": "Triples",
               "indirectos": "Triples indirectos", "simbolos": "Tabla de símbolos"}

    def mostrar(texto):
        salida.config(state="normal")
        salida.delete("1.0", "end")
        salida.insert("1.0", texto)
        salida.config(state="disabled")

    def filas_actuales():
        if modo.get() == "cuadruplos":
            return QUAD_HEADERS, to_quads(ultimo["code"])
        if modo.get() == "triples":
            return TRIPLE_HEADERS, to_triples(ultimo["code"])
        if modo.get() == "indirectos":
            return INDIRECT_HEADERS, to_indirect(ultimo["code"])
        return SYMBOL_HEADERS, ultimo["simbolos"]

    def refrescar_tabla():
        headers, rows = filas_actuales()
        tree.delete(*tree.get_children())
        tree["columns"] = headers
        for h in headers:
            ancho = {"#": 50, "op": 80, "descripción": 190}.get(h, 110)
            tree.heading(h, text=h)
            tree.column(h, width=ancho, anchor="w" if h == "descripción" else "center")
        for r in rows:
            op = str(r[headers.index("op")]) if "op" in headers else ""
            tag = ("label",) if op == "label" else (
                ("salto",) if op == "goto" or op.startswith("if") else ())
            tree.insert("", "end", values=r, tags=tag)

    def on_generar():
        entrada.tag_remove("error", "1.0", "end")
        entrada.tag_remove("columna", "1.0", "end")
        try:
            res = compile_source(entrada.get("1.0", "end"))
        except CompilerError as e:
            ultimo.update(VACIO)
            mostrar("")
            refrescar_tabla()
            estado.set(f"✖ {e}")
            lbl.config(foreground="#b00020")
            if e.line:
                entrada.tag_add("error", f"{e.line}.0", f"{e.line}.end")
                entrada.see(f"{e.line}.0")
                if e.col:
                    entrada.tag_add("columna", f"{e.line}.{e.col - 1}")
            return
        ultimo.update(res)
        mostrar(to_text(res["code"]))
        refrescar_tabla()
        estado.set(f"✔ Entrada válida. {resumen(res)}")
        lbl.config(foreground="#1b7f3b")

    def on_limpiar():
        entrada.delete("1.0", "end")
        entrada.tag_remove("error", "1.0", "end")
        entrada.tag_remove("columna", "1.0", "end")
        ultimo.update(VACIO)
        mostrar("")
        refrescar_tabla()
        estado.set("Caja de entrada vacía.")
        lbl.config(foreground="")

    def on_ejemplo(_evento=None):
        on_limpiar()
        entrada.insert("1.0", EJEMPLOS[combo.get()])
        entrada.edit_reset()
        estado.set(f"Ejemplo cargado: {combo.get()}. Presiona «Generar código».")

    def on_guardar():
        if not ultimo["code"]:
            messagebox.showinfo("Guardar", "Primero genera el código.")
            return
        ruta = filedialog.asksaveasfilename(defaultextension=".txt",
                                            filetypes=[("Texto", "*.txt")])
        if not ruta:
            return
        headers, rows = filas_actuales()
        nombre = NOMBRES[modo.get()]
        with open(ruta, "w", encoding="utf-8") as f:
            f.write("CÓDIGO DE 3 DIRECCIONES\n" + to_text(ultimo["code"]) + "\n\n")
            f.write(nombre.upper() + "\n" + format_table(headers, rows) + "\n")

    for valor, texto in NOMBRES.items():
        ttk.Radiobutton(sel, text=texto, variable=modo, value=valor,
                        command=refrescar_tabla).pack(side="left", padx=(10, 0))
    entrada.tag_config("columna", background="#ff8080")
    entrada.tag_raise("columna")

    def ver_registro():
        if not ultimo["code"]:
            messagebox.showinfo("Registro de cambios", "Primero genera el código.")
            return
        win = tk.Toplevel(root)
        win.title("Registro de cambios - Optimización")
        win.geometry("760x600")
        win.columnconfigure(0, weight=1)
        win.columnconfigure(1, weight=1)
        win.rowconfigure(2, weight=2)
        win.rowconfigure(4, weight=3)

        def caja(texto, **grid):
            t = scrolledtext.ScrolledText(win, font=("Consolas", 10), height=8,
                                          width=30, wrap="word")
            t.insert("1.0", texto)
            t.config(state="disabled")
            t.grid(sticky="nsew", padx=8, **grid)

        ttk.Label(win, text=resumen(ultimo), font=("Segoe UI", 12, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=8, pady=8)
        ttk.Label(win, text="Cambios realizados").grid(row=1, column=0, sticky="w", padx=8)
        cambios = "\n".join(f"{i}. {c}" for i, c in enumerate(ultimo["log"], 1))
        caja(cambios or "No hubo nada que optimizar.", row=2, column=0, columnspan=2)
        ttk.Label(win, text="Antes (sin optimizar)").grid(row=3, column=0, sticky="w", padx=8)
        ttk.Label(win, text="Después (optimizado)").grid(row=3, column=1, sticky="w", padx=8)
        caja(to_text(ultimo["original"]), row=4, column=0, pady=(0, 8))
        caja(to_text(ultimo["code"]), row=4, column=1, pady=(0, 8))

    menu = tk.Menu(root)
    archivo = tk.Menu(menu, tearoff=0)
    archivo.add_command(label="Guardar salida", command=on_guardar)
    archivo.add_command(label="Salir", command=root.destroy)
    menu.add_cascade(label="Archivo", menu=archivo)
    menu.add_command(label="Registro de cambios", command=ver_registro)
    root.config(menu=menu)

    ttk.Button(botones, text="Generar código de 3 direcciones", command=on_generar).pack(side="left")
    ttk.Button(botones, text="Limpiar", command=on_limpiar).pack(side="left", padx=6)
    ttk.Button(botones, text="Guardar salida", command=on_guardar).pack(side="left")
    ttk.Label(botones, text="Código de ejemplo:").pack(side="left", padx=(20, 6))
    combo = ttk.Combobox(botones, values=list(EJEMPLOS), state="readonly",
                         width=38, height=len(EJEMPLOS))
    combo.current(0)
    combo.pack(side="left")
    combo.bind("<<ComboboxSelected>>", on_ejemplo)

    refrescar_tabla()
    root.mainloop()


if __name__ == "__main__":
    main()
