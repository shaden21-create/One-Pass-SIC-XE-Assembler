
import sys
from optab import OPTAB

DIRECTIVES = ["START", "END", "LTORG", "RESW", "RESB", "WORD", "BYTE"]

REGISTERS = {"A": 0, "X": 1, "L": 2, "B": 3, "S": 4, "T": 5, "F": 6,
             "PC": 8, "SW": 9}
FORMAT5_REGISTERS = ["A", "X", "L", "B", "S", "T"]

# What operands each format 2 instruction takes:
#   "rr" = two registers, "r" = one register,
#   "rn" = register and a number, "n" = a number
FORMAT2_OPERANDS = {"ADDR": "rr", "COMPR": "rr", "DIVR": "rr", "MULR": "rr",
                    "RMO": "rr", "SUBR": "rr", "CLEAR": "r", "TIXR": "r",
                    "SHIFTL": "rn", "SHIFTR": "rn", "SVC": "n"}


# ---------- Small helpers ----------

def hex_of(value, digits):
    """Number -> hex text with exactly `digits` digits.
    Negative numbers become two's complement, e.g. hex_of(-3, 3) -> 'FFD'."""
    value = value & ((1 << (4 * digits)) - 1)
    return format(value, "0" + str(digits) + "X")


def is_number(text):
    """'5', '-12' -> True"""
    return text.lstrip("-").isdigit()


def is_name(text):
    """A valid label: starts with a letter, then letters, digits or '_'."""
    if text == "" or not text[0].isalpha():
        return False
    for ch in text:
        if not (ch.isalnum() or ch == "_"):
            return False
    return True


# ---------- Step 1: split a line into label / op / operand ----------

def parse_line(text):
    if text.strip() == "" or text.strip().startswith("."):
        return None                     # blank line or comment line

    words = text.split()

    if text[0] != " " and text[0] != "\t":
        label = words[0].upper()        # line starts with a label
        words = words[1:]
    else:
        label = ""

    if len(words) > 0:
        op = words[0].upper()
    else:
        op = ""                         # label alone on the line (error later)

    if len(words) > 1:
        operand = words[1]
    else:
        operand = ""

    return {"label": label, "op": op, "operand": operand}


def line_text(line):
    """A line written back in the TESTFW column layout."""
    return (line["label"].ljust(8) + line["op"].ljust(8) + line["operand"]).rstrip()


# ---------- Step 2: sizes ----------

def byte_constant_error(text):
    """Checks C'...' or X'...'. Returns an error message, or None if OK."""
    if len(text) < 4 or text[0] not in "CX" or text[1] != "'" or text[-1] != "'":
        return "bad constant " + text
    inside = text[2:-1]
    if text[0] == "X":
        for ch in inside:
            if ch.upper() not in "0123456789ABCDEF":
                return "bad hex digit in " + text
        if len(inside) % 2 == 1:
            return "odd number of hex digits in " + text
    return None


def byte_size(text):
    """Size of C'...' or X'...' (used by BYTE and by literals)."""
    inside = text[2:-1]                 # C'OK' -> OK     X'01' -> 01
    if text[0] == "C":
        return len(inside)              # one byte per character
    else:
        return (len(inside) + 1) // 2   # two hex digits per byte


def byte_code(text):
    """Object code of C'...' or X'...'."""
    inside = text[2:-1]
    if text[0] == "C":
        code = ""
        for ch in inside:
            code = code + format(ord(ch), "02X")    # 'O' -> 4F, 'K' -> 4B
        return code
    else:
        return inside.upper()                       # X'01' -> 01


def size_of(line):
    """How many bytes the line takes (also for lines with errors)."""
    op = line["op"]
    operand = line["operand"]

    if op == "" or op in ("START", "END", "LTORG"):
        return 0
    if op == "WORD":
        return 3
    if op == "RESW":
        if operand.isdigit():
            return 3 * int(operand)
        return 0
    if op == "RESB":
        if operand.isdigit():
            return int(operand)
        return 0
    if op == "BYTE":
        if len(operand) >= 3 and operand[0] in "CX" and operand[1] == "'" and operand[-1] == "'":
            return byte_size(operand)
        return 0

    if op[0] == "+":
        return 4                        # format 4
    if op[0] == "&":
        return 3                        # format 6

    if op in OPTAB:
        opcode, fmt = OPTAB[op]
        if fmt == 5:
            return 3                    # format 5 is 3 bytes
        return fmt                      # format 1 -> 1, 2 -> 2, 3 -> 3
    return 0                            # unknown instruction


# ---------- Step 3: which label (if any) does this line use? ----------

def symbol_used(line):
    op = line["op"]
    operand = line["operand"]
    if op == "" or operand == "":
        return None
    if op[0] == "+" or op[0] == "&":
        op = op[1:]                     # "+STA" -> "STA"
    if operand[0] == "=":
        return None                     # a literal, handled separately

    # Only memory instructions (format 3/4/6) and WORD can use a label.
    if op in OPTAB:
        opcode, fmt = OPTAB[op]
        if fmt != 3:
            return None
    elif op != "WORD":
        return None

    name = operand
    if name[0] == "#" or name[0] == "@":
        name = name[1:]                 # "#5" -> "5"   "@PTR" -> "PTR"
    name = name.split(",")[0]           # "BUFFER,X" -> "BUFFER"

    if not is_name(name):
        return None                     # a number like #5, not a label
    return name


# ---------- Step 8: errors (R8) ----------

def check_errors(line):
    """Everything that can be checked by looking at the line alone.
    Returns a list of error messages (empty if the line is fine)."""
    op = line["op"]
    operand = line["operand"]
    if op == "":
        return ["missing instruction"]

    prefix = ""
    base = op
    if op[0] == "+" or op[0] == "&":
        prefix = op[0]
        base = op[1:]

    if base not in OPTAB and base not in DIRECTIVES:
        return ["unknown instruction " + op]

    # ----- directives -----
    if base in DIRECTIVES:
        if prefix != "":
            return ["wrong prefix '" + prefix + "' on directive " + base]
        if base == "START":
            try:
                int(operand, 16)
            except ValueError:
                return ["bad operand for START: '" + operand + "' (must be hex)"]
        if base == "RESW" or base == "RESB":
            if not operand.isdigit():
                return ["bad operand for " + base + ": '" + operand + "'"]
        if base == "WORD":
            if not (is_number(operand) or is_name(operand)):
                return ["bad operand for WORD: '" + operand + "'"]
        if base == "BYTE":
            err = byte_constant_error(operand)
            if err is not None:
                return [err]
        if base == "LTORG" and operand != "":
            return ["LTORG takes no operand"]
        if base == "END" and operand != "" and not is_name(operand):
            return ["bad operand for END: '" + operand + "'"]
        return []

    opcode, fmt = OPTAB[base]

    # ----- prefix only allowed on format 3/4 instructions -----
    if prefix != "" and fmt != 3:
        return ["wrong prefix '" + prefix + "' on format " + str(fmt) + " instruction " + base]

    # ----- format 1 -----
    if fmt == 1:
        if operand != "":
            return [base + " takes no operand"]
        return []

    # ----- format 2 -----
    if fmt == 2:
        parts = operand.split(",")
        kind = FORMAT2_OPERANDS[base]
        ok = True
        if kind == "rr":
            ok = len(parts) == 2 and parts[0] in REGISTERS and parts[1] in REGISTERS
        elif kind == "r":
            ok = len(parts) == 1 and parts[0] in REGISTERS
        elif kind == "rn":
            ok = (len(parts) == 2 and parts[0] in REGISTERS and parts[1].isdigit()
                  and 1 <= int(parts[1]) <= 16)
        elif kind == "n":
            ok = len(parts) == 1 and parts[0].isdigit() and int(parts[0]) <= 15
        if not ok:
            return ["bad operand for " + base + ": '" + operand + "'"]
        return []

    # ----- format 5: register,constant -----
    if fmt == 5:
        parts = operand.split(",")
        if len(parts) != 2:
            return ["bad operand for " + base + ": '" + operand + "' (expected register,constant)"]
        if parts[0] not in FORMAT5_REGISTERS:
            return ["format 5 register error: '" + parts[0] + "' (allowed: A, X, L, B, S, T)"]
        if not parts[1].isdigit() or int(parts[1]) > 255:
            return ["format 5 constant error: '" + parts[1] + "' (must be 0 to 255)"]
        return []

    # ----- formats 3, 4, 6 -----
    if base == "RSUB":
        if operand != "":
            return ["RSUB takes no operand"]
        return []
    if operand == "":
        return ["missing operand for " + op]
    if operand[0] == "=":
        err = byte_constant_error(operand[1:])
        if err is not None:
            return [err]
        if operand[1] == "C" and byte_size(operand[1:]) == 0:
            return ["empty literal " + operand]
        return []
    if prefix == "&":
        if operand[0] == "#" or operand[0] == "@":
            return ["format 6 does not allow # or @ ('" + operand + "')"]
        if operand.upper().endswith(",X"):
            return ["format 6 does not allow ,X (indexed) ('" + operand + "')"]
    name = operand
    if name[0] == "#" or name[0] == "@":
        name = name[1:]
    if name.upper().endswith(",X"):
        name = name[:-2]
    if not (name.isdigit() or is_name(name)):
        return ["bad operand '" + operand + "'"]
    return []


ERRORS = []     # every error message (for the summary at the end)
EVENTS = []     # what happened on the current line: (kind, text) pairs
QUIET = False   # True when called from the GUI (no console printing)


def error(line, message):
    """Report an error on the console and in the trace."""
    text = "ERROR (line " + str(line["lineno"]) + "): " + message
    if not QUIET:
        print(text)
    ERRORS.append(text)
    EVENTS.append(("error", text))


# ---------- Tables (R2) ----------

# SYMTAB: name -> {"address", "defined", "refs"}   refs = lines waiting for it
SYMTAB = {}
# LITTAB: literal text -> {"address", "placed", "refs"}
LITTAB = {}
POOL = []       # literals waiting for the next pool, in order of first use


def known_address(name):
    """Address of a defined label or a placed literal, else None."""
    if name in SYMTAB and SYMTAB[name]["defined"]:
        return SYMTAB[name]["address"]
    if name in LITTAB and LITTAB[name]["placed"]:
        return LITTAB[name]["address"]
    return None


# ---------- Step 4: turn one line into hex object code ----------

def encode(line):
    """Returns the object code as hex text ('' if the line makes no code
    or has an error). Unknown labels/literals give zeros in the address."""
    op = line["op"]
    operand = line["operand"]
    address = line["address"]

    prefix = ""
    if op[0] == "+" or op[0] == "&":
        prefix = op[0]
        op = op[1:]

    # ----- data -----
    if op == "BYTE":
        return byte_code(operand)
    if op == "WORD":
        if is_number(operand):
            return hex_of(int(operand), 6)          # WORD 5 -> 000005
        target = known_address(operand)
        if target is None:
            return "000000"                          # forward reference
        return hex_of(target, 6)                     # WORD RESULT -> 000002

    if op not in OPTAB:
        return ""                    # START, END, RESW, RESB, LTORG: no code

    opcode, fmt = OPTAB[op]

    # ----- format 1 -----
    if fmt == 1:
        return hex_of(opcode, 2)

    # ----- format 2 -----
    if fmt == 2:
        parts = operand.split(",")
        kind = FORMAT2_OPERANDS[op]
        if kind == "n":
            r1, r2 = int(parts[0]), 0
        elif kind == "rn":
            r1, r2 = REGISTERS[parts[0]], int(parts[1]) - 1
        elif kind == "r":
            r1, r2 = REGISTERS[parts[0]], 0
        else:
            r1, r2 = REGISTERS[parts[0]], REGISTERS[parts[1]]
        return hex_of(opcode, 2) + hex_of(r1, 1) + hex_of(r2, 1)

    # ----- format 5: opcode | register | 0 | constant -----
    if fmt == 5:
        reg, const = operand.split(",")
        return hex_of(opcode, 2) + hex_of(REGISTERS[reg], 1) + "0" + hex_of(int(const), 2)

    # ----- formats 3, 4, 6: work out n, i, x and the target -----
    n, i, x = 1, 1, 0
    if operand.startswith("#"):
        n, i = 0, 1
        operand = operand[1:]
    elif operand.startswith("@"):
        n, i = 1, 0
        operand = operand[1:]
    if operand.upper().endswith(",X"):
        x = 1
        operand = operand[:-2]

    if operand == "":                       # RSUB
        kind, target = "constant", 0
    elif operand.isdigit():                 # #5
        kind, target = "constant", int(operand)
    else:
        target = known_address(operand)     # label or literal
        if target is None:
            kind, target = "forward", 0
        else:
            kind = "address"

    # ----- format 6: opcode (n=i=0) | 16-bit address -----
    if prefix == "&":
        if target > 0xFFFF:
            error(line, "format 6 address " + hex_of(target, 5) + " is above FFFF")
            return ""
        return hex_of(opcode, 2) + hex_of(target, 4)

    first_byte = opcode + n * 2 + i         # opcode with n and i added

    # ----- format 4: first byte | x b p e (e=1) | 20-bit address -----
    if prefix == "+":
        if target > 0xFFFFF:
            error(line, "format 4 address/constant " + str(target) + " is too big")
            return ""
        return hex_of(first_byte, 2) + hex_of(x * 8 + 1, 1) + hex_of(target, 5)

    # ----- format 3: first byte | x b p e | 12-bit disp -----
    if kind == "constant":
        if target > 4095:
            error(line, "constant " + str(target) + " does not fit in format 3 (max 4095)")
            return ""
        p, disp = 0, target                 # #5 -> disp is just 5
    elif kind == "forward":
        p, disp = 1, 0                      # dummy zeros, p = 1
    else:
        p = 1
        disp = target - (address + 3)       # PC = next instruction
        if disp < -2048 or disp > 2047:
            error(line, "format 3 displacement out of range (" + str(disp)
                  + ", allowed -2048 to 2047)")
            return ""
    return hex_of(first_byte, 2) + hex_of(x * 8 + p * 2, 1) + hex_of(disp, 3)


# ---------- Step 6: masks and T records (R6) ----------

def mask_of(line):
    """'01F', '00F' or '03F' if the item holds a known (final) address,
    otherwise '000'."""
    op = line["op"]
    if op[0] == "+":
        mask = "01F"            # format 4: last 5 hex digits are the address
    elif op[0] == "&":
        mask = "00F"            # format 6: last 4 hex digits
    elif op == "WORD":
        mask = "03F"            # WORD: all 6 hex digits
    else:
        return "000"            # formats 1, 2, 3, 5, BYTE: never relocated

    name = line["operand"].lstrip("#@").split(",")[0]
    if is_name(name) or name.startswith("="):
        if known_address(name) is not None:
            return mask         # known label/literal -> needs relocation
    return "000"                # a number, or still zeros (forward ref)


RECORDS = []                                         # finished T records
current = {"start": 0, "code": "", "mask": "000"}    # the open T record


def t_record(start, code, mask):
    length = len(code) // 2                          # 2 hex digits = 1 byte
    return "T" + hex_of(start, 6) + hex_of(length, 2) + mask + code


def flush():
    """Close the open T record (if it has anything) and save it."""
    if current["code"] != "":
        RECORDS.append(t_record(current["start"], current["code"], current["mask"]))
    current["code"] = ""
    current["mask"] = "000"


def add_item(address, code, mask):
    """Add one item's code to the open T record, cutting when needed."""
    if code == "":
        return
    if current["code"] != "":
        end = current["start"] + len(current["code"]) // 2
        if address != end:                                    # gap (RESW/RESB)
            flush()
        elif len(current["code"]) // 2 + len(code) // 2 > 30:  # too long
            flush()
    if current["code"] == "":
        current["start"] = address
    current["code"] = current["code"] + code
    if mask != "000":           # item holds a final address:
        current["mask"] = mask  # mark it and cut right after it
        flush()


def write_correction(old_line):
    """One T record that rewrites a whole earlier instruction (R4)."""
    code = encode(old_line)
    if code == "":
        EVENTS.append(("error", "no correction written for line " + str(old_line["lineno"])))
        return
    mask = mask_of(old_line)
    RECORDS.append(t_record(old_line["address"], code, mask))
    EVENTS.append(("correction", "correction for line " + str(old_line["lineno"]) + " at "
                   + hex_of(old_line["address"], 4) + ": " + code + "  (mask " + mask + ")"))


# ---------- Step 5: literal pools (R5) ----------

def place_pool(line, address):
    """LTORG or END: put every waiting literal in memory, then correct
    the lines that used it. Returns the address after the pool."""
    if len(POOL) == 0:
        return address
    for lit in POOL:
        LITTAB[lit]["address"] = address
        LITTAB[lit]["placed"] = True
        code = byte_code(lit[1:])                  # lit[1:] drops the '='
        EVENTS.append(("literal", "literal " + lit + " placed at " + hex_of(address, 4) + ": " + code))
        add_item(address, code, "000")             # pool bytes: mask 000
        address = address + byte_size(lit[1:])

    flush()                     # close the record before the corrections
    for lit in POOL:            # literal by literal, each in reference order
        for old_line in LITTAB[lit]["refs"]:
            write_correction(old_line)
        LITTAB[lit]["refs"] = []

    POOL.clear()
    return address


# ---------- Step 7: rearrangement (R1) ----------

def layout(lines):
    """If the lines were in this order, where would everything be?
    Returns: address of each line, address of each label, of each literal."""
    line_addr = []
    labels = {}
    literals = {}
    pool = []
    address = 0
    for line in lines:
        if line["op"] == "START" and check_errors(line) == []:
            address = int(line["operand"], 16)
        line_addr.append(address)
        if line["label"] != "" and line["op"] != "START" and line["label"] not in labels:
            labels[line["label"]] = address
        operand = line["operand"]
        if (operand.startswith("=") and byte_constant_error(operand[1:]) is None
                and operand not in literals and operand not in pool):
            pool.append(operand)
        address = address + size_of(line)
        if line["op"] == "LTORG" or line["op"] == "END":
            for lit in pool:
                literals[lit] = address
                address = address + byte_size(lit[1:])
            pool = []
    return line_addr, labels, literals


def format3_target(line):
    """The label or literal a format 3 instruction uses (None if not format 3)."""
    op = line["op"]
    if op == "" or op[0] == "+" or op[0] == "&":
        return None                       # format 4 / 6: no range problem
    if op not in OPTAB or OPTAB[op][1] != 3:
        return None
    if line["operand"].startswith("="):
        return line["operand"]            # literal
    return symbol_used(line)              # label (None for #5, RSUB)


def out_of_range(lines):
    """Line numbers of format 3 instructions whose displacement is too big."""
    line_addr, labels, literals = layout(lines)
    bad = []
    for k in range(len(lines)):
        name = format3_target(lines[k])
        if name in labels:
            target = labels[name]
        elif name in literals:
            target = literals[name]
        else:
            continue
        disp = target - (line_addr[k] + 3)
        if disp < -2048 or disp > 2047:
            bad.append(lines[k]["lineno"])
    return bad


def is_variable(line):
    """Labeled RESW, RESB, BYTE, or WORD with a number."""
    if line["label"] == "":
        return False
    op = line["op"]
    if op == "RESW" or op == "RESB" or op == "BYTE":
        return True
    if op == "WORD" and is_number(line["operand"]):
        return True
    return False


def order_with(lines, moved):
    """START, then the moved variables (original order), then everything else."""
    top = [lines[0]]
    variables = []
    rest = []
    for line in lines[1:]:
        if line["lineno"] in moved:
            variables.append(line)
        else:
            rest.append(line)
    return top + variables + rest


def position(lines, lineno):
    for k in range(len(lines)):
        if lines[k]["lineno"] == lineno:
            return k
    return -1


def rearrange(lines):
    """Returns (new list of lines, report lines)."""
    by_number = {}
    for line in lines:
        by_number[line["lineno"]] = line

    bad_before = out_of_range(lines)      # already broken in the original: ignore
    moved = []
    report = []

    for line in lines:
        label = line["label"]
        if line["op"] == "WORD" and label != "" and not is_variable(line):
            report.append(label + ": not moved (WORD with a label operand stays in place)")
            continue
        if not is_variable(line):
            continue

        trial = order_with(lines, moved + [line["lineno"]])
        newly_bad = []
        for n in out_of_range(trial):
            if n not in bad_before:
                newly_bad.append(n)

        if len(newly_bad) > 0:
            blocker = by_number[newly_bad[0]]
            report.append(label + ": not moved, blocked by line " + str(blocker["lineno"])
                          + " (" + blocker["op"] + " " + blocker["operand"]
                          + "), which would be out of format 3 range")
        else:
            moved.append(line["lineno"])
            if position(lines, line["lineno"]) == position(trial, line["lineno"]):
                report.append(label + ": moved (already right after START, position unchanged)")
            else:
                report.append(label + ": moved to just after START")

    if len(report) == 0:
        report.append("(no variable definitions)")
    return order_with(lines, moved), report


# ---------- Step 8: the trace (R7) ----------

TRACE = []      # lines of the trace file
STEPS = []      # the same information, kept as data for the GUI


def table_rows():
    """Current SYMTAB and LITTAB as simple rows (lists of text)."""
    sym_rows = []
    for name in SYMTAB:
        s = SYMTAB[name]
        refs = []
        for r in s["refs"]:
            refs.append("line " + str(r["lineno"]) + " (" + hex_of(r["address"], 4) + ")")
        sym_rows.append([name,
                         hex_of(s["address"], 4) if s["defined"] else "----",
                         "yes" if s["defined"] else "no",
                         ", ".join(refs) if refs else "-"])
    lit_rows = []
    for lit in LITTAB:
        l = LITTAB[lit]
        refs = []
        for r in l["refs"]:
            refs.append("line " + str(r["lineno"]) + " (" + hex_of(r["address"], 4) + ")")
        lit_rows.append([lit, str(byte_size(lit[1:])),
                         hex_of(l["address"], 4) if l["placed"] else "----",
                         "yes" if l["placed"] else "no",
                         ", ".join(refs) if refs else "-"])
    return sym_rows, lit_rows


def trace_state(line, header, end_record):
    sym_rows, lit_rows = table_rows()
    open_record = ""
    if current["code"] != "":
        open_record = t_record(current["start"], current["code"], current["mask"])

    # Which format is this line? (the GUI colors lines by format)
    op = line["op"]
    if op == "":
        fmt = "dir"
    elif op[0] == "+":
        fmt = "4"
    elif op[0] == "&":
        fmt = "6"
    elif op in OPTAB:
        fmt = str(OPTAB[op][1])
    elif op == "WORD" or op == "BYTE":
        fmt = "data"
    else:
        fmt = "dir"                       # START, END, RESW, RESB, LTORG

    # Keep a copy for the GUI
    STEPS.append({
        "fmt": fmt,
        "lineno": line["lineno"], "locctr": hex_of(line["address"], 4),
        "label": line["label"], "op": line["op"], "operand": line["operand"],
        "events": [list(e) for e in EVENTS],
        "symtab": sym_rows, "littab": lit_rows,
        "header": header, "records": list(RECORDS),
        "open": open_record, "end": end_record,
    })

    # Write it into the trace file
    T = TRACE
    T.append("=" * 78)
    T.append("Line " + str(line["lineno"]).ljust(4) + " LOCCTR " + hex_of(line["address"], 4)
             + "    " + line_text(line))
    T.append("-" * 78)
    if len(EVENTS) == 0:
        T.append("Object code: (none)")
    for kind, text in EVENTS:
        T.append(text)

    T.append("")
    T.append("SYMTAB")
    T.append("  Name      Address  Defined  Pending references")
    if len(sym_rows) == 0:
        T.append("  (empty)")
    for row in sym_rows:
        T.append("  " + row[0].ljust(10) + row[1].ljust(9) + row[2].ljust(9) + row[3])

    T.append("")
    T.append("LITTAB")
    T.append("  Literal     Length  Address  Placed  Pending references")
    if len(lit_rows) == 0:
        T.append("  (empty)")
    for row in lit_rows:
        T.append("  " + row[0].ljust(12) + row[1].ljust(8) + row[2].ljust(9)
                 + row[3].ljust(8) + row[4])

    T.append("")
    T.append("RECORDS SO FAR")
    T.append("  " + header)
    for r in RECORDS:
        T.append("  " + r)
    if open_record != "":
        T.append("  " + open_record + "   (open)")
    if end_record != "":
        T.append("  " + end_record)
    T.append("")


# ---------- Assemble a whole program ----------

def reset():
    """Empty every table, so we can assemble more than once (GUI)."""
    SYMTAB.clear()
    LITTAB.clear()
    POOL.clear()
    RECORDS.clear()
    ERRORS.clear()
    EVENTS.clear()
    TRACE.clear()
    STEPS.clear()
    current["start"] = 0
    current["code"] = ""
    current["mask"] = "000"


def assemble(source_text, source_name):
    """Assemble the program in source_text. Returns a dictionary with
    everything: rearranged source, object program, trace, steps, errors."""
    reset()

    # Read the source
    original = []
    number = 0
    for text in source_text.splitlines():
        number = number + 1
        line = parse_line(text)
        if line is not None:
            line["lineno"] = number       # line number in the original file
            original.append(line)
    if len(original) == 0:
        return {"name": source_name, "report": [], "rearranged": [], "steps": [],
                "object": [], "trace": "", "errors": ["ERROR: the source is empty"]}

    # R1: rearrange
    lines, report = rearrange(original)
    rearranged = []
    for line in lines:
        rearranged.append(line_text(line))

    TRACE.append("TRACE OF " + source_name)
    TRACE.append("")
    TRACE.append("REARRANGEMENT REPORT (R1)")
    for r in report:
        TRACE.append("  " + r)
    TRACE.append("")

    # From now on, line numbers are line numbers in the rearranged file
    for k in range(len(lines)):
        lines[k]["lineno"] = k + 1

    program_name = ""
    start_address = 0
    address = 0
    first_instruction = None      # address of the first executable instruction
    header = ""
    end_record = ""

    for line in lines:
        EVENTS.clear()
        op = line["op"]

        errors = check_errors(line)
        if op == "START":
            program_name = line["label"]
            if errors == []:
                address = int(line["operand"], 16)
            start_address = address
        line["address"] = address
        for e in errors:
            error(line, e)
        has_error = len(errors) > 0

        if header == "":
            header = "H" + program_name.ljust(6)[:6] + hex_of(start_address, 6) + "000000"

        # 1) Does this line DEFINE a label? (before the line is assembled, R4.3)
        label = line["label"]
        if label != "" and op != "START":
            if label in SYMTAB and SYMTAB[label]["defined"]:
                error(line, "duplicate label " + label)
                has_error = True
            else:
                if label not in SYMTAB:
                    SYMTAB[label] = {"address": None, "defined": False, "refs": []}
                SYMTAB[label]["address"] = address
                SYMTAB[label]["defined"] = True
                if len(SYMTAB[label]["refs"]) > 0:
                    flush()                           # close the open record
                    for old_line in SYMTAB[label]["refs"]:
                        write_correction(old_line)    # one record per reference
                    SYMTAB[label]["refs"] = []

        if not has_error:
            # 2) Forward reference to a label?
            name = symbol_used(line)
            if name is not None and known_address(name) is None:
                if name not in SYMTAB:
                    SYMTAB[name] = {"address": None, "defined": False, "refs": []}
                SYMTAB[name]["refs"].append(line)

            # 3) A literal? (forward reference until its pool is placed)
            lit = line["operand"]
            if lit.startswith("="):
                if lit not in LITTAB:
                    LITTAB[lit] = {"address": None, "placed": False, "refs": []}
                if not LITTAB[lit]["placed"]:
                    if lit not in POOL:
                        POOL.append(lit)
                    LITTAB[lit]["refs"].append(line)

            # 4) Object code -> T record
            code = encode(line)
            if code != "":
                mask = mask_of(line)
                if mask != "000":
                    EVENTS.append(("code", "Object code: " + code + "  (mask " + mask
                                   + ", record cut after it)"))
                else:
                    EVENTS.append(("code", "Object code: " + code))
                add_item(address, code, mask)

            base = op.lstrip("+&")
            if first_instruction is None and base in OPTAB:
                first_instruction = address

        if not QUIET:
            print(str(line["lineno"]).rjust(3), hex_of(address, 4), line_text(line))

        address = address + size_of(line)

        # 5) LTORG or END: place the literal pool
        if op == "LTORG" or op == "END":
            address = place_pool(line, address)

        # 6) END: finish the program
        if op == "END":
            flush()
            for name in SYMTAB:
                if not SYMTAB[name]["defined"]:
                    error(line, "undefined symbol " + name)
            header = header[:13] + hex_of(address - start_address, 6)
            entry = first_instruction if first_instruction is not None else start_address
            if line["operand"] != "":
                target = known_address(line["operand"])
                if target is None:
                    error(line, "END operand " + line["operand"] + " is not a defined label")
                else:
                    entry = target
            end_record = "E" + hex_of(entry, 6)

        trace_state(line, header, end_record)
        if op == "END":
            break

    if end_record == "":                  # the source had no END line
        ERRORS.append("ERROR: no END statement")
        flush()
        header = header[:13] + hex_of(address - start_address, 6)
        start = first_instruction if first_instruction is not None else start_address
        end_record = "E" + hex_of(start, 6)

    TRACE.append("=" * 78)
    TRACE.append("ERRORS: " + str(len(ERRORS)))
    for e in ERRORS:
        TRACE.append("  " + e)

    return {
        "name": source_name,
        "report": report,
        "rearranged": rearranged,
        "steps": list(STEPS),
        "object": [header] + list(RECORDS) + [end_record],
        "trace": "\n".join(TRACE) + "\n",
        "errors": list(ERRORS),
    }


def write_outputs(result, name):
    """Write the three files the project asks for."""
    out = open(name + "_student_rearranged.txt", "w")
    out.write("\n".join(result["rearranged"]) + "\n")
    out.close()
    out = open(name + "_student_obj.txt", "w")
    out.write("\n".join(result["object"]) + "\n")
    out.close()
    out = open(name + "_student_trace.txt", "w")
    out.write(result["trace"])
    out.close()


# ---------- Run from the command line ----------

if __name__ == "__main__":
    SOURCE = "TESTFW.txt"
    if len(sys.argv) > 1:
        SOURCE = sys.argv[1]
    NAME = SOURCE[:-4] if SOURCE.lower().endswith(".txt") else SOURCE

    file = open(SOURCE)
    result = assemble(file.read(), SOURCE)
    file.close()
    write_outputs(result, NAME)

    print()
    print("Object program:")
    for record in result["object"]:
        print(record)
    print()
    print(len(result["errors"]), "error(s).")
    print("Wrote", NAME + "_student_rearranged.txt,", NAME + "_student_obj.txt,",
          NAME + "_student_trace.txt")
