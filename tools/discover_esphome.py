"""Generate an ESPHome package from read-only FRU captures and explicit types."""
import argparse
from pathlib import Path
import yaml
from sinara_slow.discovery import package

def pairs(values, convert):
    result = {}
    for value in values:
        key, val = value.split("=", 1); slot = int(key)
        if not 1 <= slot <= 8 or slot in result:
            raise ValueError("unique slots 1..8 required")
        result[slot] = convert(val)
    return result

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fru", action="append", default=[], metavar="SLOT=FILE")
    p.add_argument("--assign", action="append", default=[], metavar="SLOT=TYPE")
    p.add_argument("--fpga-id", default="fabric")
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    result = package(pairs(a.fru, lambda v: Path(v).read_bytes()), pairs(a.assign, str), a.fpga_id)
    # Exclusive creation: never overwrite the user's application or an old package.
    with a.output.open("x") as f:
        yaml.safe_dump(result, f, sort_keys=False)
if __name__ == "__main__":
    main()
