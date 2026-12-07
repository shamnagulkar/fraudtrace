"""Parse HI-Small_Patterns.txt into laundering attempts (03_DATA §3, rule R3).

The file is a list of blocks:

    BEGIN LAUNDERING ATTEMPT - CYCLE:  Max 10 hops
    2022/09/04 09:44,0010057,803DE1580,0028628,80ACEE280,11364.12,Australian Dollar,...,ACH,1
    ...
    END LAUNDERING ATTEMPT - CYCLE

Rows inside a block are NOT always in time order (e.g. STACK blocks), so nothing here
assumes that the first row is the start of the attempt. The start is chosen later, after
the rows are joined to transactions, by sorting on (timestamp, tx_id).
"""
import csv
from dataclasses import dataclass, field

BEGIN = "BEGIN LAUNDERING ATTEMPT - "
END = "END LAUNDERING ATTEMPT - "
N_FIELDS = 11  # same 11 columns as HI-Small_Trans.csv


@dataclass
class Attempt:
    attempt_id: int          # 1-based position of the block in the file
    typology: str            # e.g. "FAN-OUT", "STACK"
    header: str              # full text after "BEGIN LAUNDERING ATTEMPT - "
    rows: list = field(default_factory=list)  # each row: list of 11 strings, file order


def typology_of(header: str) -> str:
    """'FAN-OUT:  Max 16-degree Fan-Out' -> 'FAN-OUT'; 'STACK' (no colon) -> 'STACK'."""
    return header.split(":", 1)[0].strip()


def parse_patterns(path) -> list:
    """Return the attempts in file order. Raises ValueError on any malformed line."""
    attempts, current = [], None
    with open(path, newline="", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.rstrip("\r\n")
            if not line.strip():
                continue                       # blank lines separate blocks
            if line.startswith(BEGIN):
                if current is not None:
                    raise ValueError(f"line {line_no}: BEGIN inside an open block")
                header = line[len(BEGIN):].strip()
                current = Attempt(len(attempts) + 1, typology_of(header), header)
            elif line.startswith(END):
                if current is None:
                    raise ValueError(f"line {line_no}: END without BEGIN")
                if line[len(END):].strip() != current.typology:
                    raise ValueError(f"line {line_no}: END typology does not match BEGIN ({current.typology})")
                attempts.append(current)
                current = None
            else:
                if current is None:
                    raise ValueError(f"line {line_no}: data row outside a block")
                row = next(csv.reader([line]))
                if len(row) != N_FIELDS:
                    raise ValueError(f"line {line_no}: expected {N_FIELDS} fields, got {len(row)}")
                current.rows.append(row)       # kept as text: IDs have leading zeros
    if current is not None:
        raise ValueError("file ends inside an open block")
    return attempts
