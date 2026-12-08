# One-Pass SIC/XE Assembler

## Overview

This project implements a one-pass assembler for the modified SIC/XE
instruction set described in the project specification. It performs
source rearrangement, assembles the rearranged program in one pass,
generates H/T/E object records, and produces a trace file. A
browser-based graphical interface is also included.

## Files

Keep the following files together in the same directory:

-   `assembler.py` --- assembler implementation and command-line entry
    point.
-   `optab.py` --- opcode and instruction-format table.
-   `gui.py` --- local web server and GUI integration.
-   `gui.html` --- graphical interface.
-   `TESTFW.txt` --- main supplied test program (or another source
    file).
-   Generated files use the suffixes `_student_rearranged.txt`,
    `_student_obj.txt`, and `_student_trace.txt`.

The filenames above must be used exactly because `assembler.py` imports
`optab.py`, and `gui.py` reads `gui.html`.

## Requirements

-   Python 3.8 or later is recommended.
-   No third-party Python packages are required; the implementation uses
    Python's standard library.
-   A modern web browser is required for the graphical interface.
-   Internet access is not required by the Python server itself. The
    HTML references Google Fonts, so the selected web fonts may fall
    back to system fonts when offline.

## Command-line use

Place the source file in the project directory and run:

``` bash
python3 assembler.py TESTFW.txt
```

To assemble another source file:

``` bash
python3 assembler.py MYPROGRAM.txt
```

The assembler writes three files beside the source file:

``` text
MYPROGRAM_student_rearranged.txt
MYPROGRAM_student_obj.txt
MYPROGRAM_student_trace.txt
```

The object file contains the H record, generated T records, and E
record. The trace records the rearrangement report and the assembler
state after each processed source line.

## Graphical interface

1.  Keep `assembler.py`, `optab.py`, `gui.py`, and `gui.html` in the
    same directory.
2.  Put the source `.txt` files to be opened in that directory.
3.  Start the interface:

``` bash
python3 gui.py
```

To open a particular source file by default:

``` bash
python3 gui.py MYPROGRAM.txt
```

The program starts a local HTTP server on `127.0.0.1`, searching ports
8000 through 8049, and normally opens the browser automatically. If
needed, use:

``` bash
python3 gui.py --no-browser
```

Then open the local URL printed in the terminal. Stop the server with
`Ctrl+C`.

The GUI allows the user to select or edit source text, assemble it, step
through the program, inspect instruction fields, and view symbol/literal
tables, records, rearrangement information, and errors. The GUI calls
the same `assembler.assemble()` implementation used by the command-line
version.

## Implemented project features

-   R1: source rearrangement of eligible labeled data definitions,
    preserving the relative order of moved variables and checking
    format-3 PC-relative range before moving.
-   R2: LOCCTR, symbol table, and literal table with pending reference
    lists.
-   R3: instruction encoding for formats 1--6 and supported data
    directives.
-   R4: forward references represented initially with dummy zero fields
    and later corrected using separate T records.
-   R5: literal pools placed at `LTORG` and `END`, in first-use order.
-   R6: H/T/E records, T-record length handling, and half-byte
    relocation masks.
-   R7: line-by-line trace output and corresponding GUI state.
-   R8: error reporting for the cases implemented in `check_errors()`
    and the assembly process.

## Supported source language and scope

Supported directives: `START`, `END`, `LTORG`, `RESW`, `RESB`, `WORD`,
and `BYTE`.

The implementation does not support `BASE`, `NOBASE`, `EQU`, `ORG`,
`USE`, `CSECT`, or expressions in operands. SIC compatibility with
`n=i=0` for ordinary format-3 instructions is not supported; the `&`
prefix identifies format 6.

Format 5 instructions are `ADDK` and `SUBK`. Format 6 is written with
the `&` prefix. Format 4 is written with the `+` prefix.

## Test programs

The submitted test inputs include `TESTFW.txt`, `TEST2.txt`, and
`TEST3.txt`.

A local verification run of the supplied code produced: - `TESTFW.txt`:
completed with 0 reported errors. - `TEST2.txt`: completed with 0
reported errors. - `TEST3.txt`: completed with 11 reported errors. This
is an error-handling test input containing deliberately invalid
statements; the reported errors are expected to be investigated against
that test's intended cases.

These results confirm that the assembler runs on these inputs and
produces its output files. They do not replace a full test of every
possible instruction and malformed input.

## Troubleshooting

-   `ModuleNotFoundError: No module named 'optab'`: make sure the file
    is named exactly `optab.py` and is in the same directory as
    `assembler.py`.
-   GUI page cannot be opened: make sure `gui.html` is beside `gui.py`,
    check the URL printed in the terminal, and ensure the selected port
    is available.
-   No source file appears in the GUI: place the `.txt` source file in
    the same directory as `gui.py`; generated `_student_` files and
    object files are filtered from the source list.
-   Do not rename only one project file. Keep the four program files
    together using the exact names shown above.
