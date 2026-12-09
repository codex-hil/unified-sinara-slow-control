"""Offline FRU evidence -> standard ESPHome package. Never probes hardware."""

TYPES = {"max31855_parallel_8", "sc18is600", "gpio"}

def product(data):
    """IPMI FRU v1 Product Info Area, English ASCII subset; fail closed."""
    def checksum(raw):
        return sum(raw) % 256 == 0
    if len(data) < 8 or data[0] != 1 or data[6] != 0 or not checksum(data[:8]) or not data[4]:
        raise ValueError("invalid FRU common header")
    start = data[4] * 8
    if start + 3 > len(data) or data[start] != 1 or data[start+2] != 0:
        raise ValueError("unsupported FRU product area/language")
    end = start + data[start+1] * 8
    if end > len(data) or end < start+8 or not checksum(data[start:end]):
        raise ValueError("invalid FRU product checksum/length")
    fields = []; pos = start+3
    while pos < end-1:
        tag = data[pos]; pos += 1
        if tag == 0xc1:
            break
        size = tag & 63
        if tag >> 6 != 3 or pos+size > end-1 or any(c < 32 or c > 126 for c in data[pos:pos+size]):
            raise ValueError("unsupported/malformed FRU field")
        fields.append(data[pos:pos+size].decode("ascii")); pos += size
    else:
        raise ValueError("missing FRU terminator")
    if len(fields) < 7 or any(data[pos:end-1]):
        raise ValueError("incomplete FRU product area")
    result = dict(zip(("manufacturer", "model", "revision", "serial"), (fields[0],fields[1],fields[3],fields[4])))
    if not all(result[k] for k in ("manufacturer", "model", "serial")):
        raise ValueError("FRU identity missing")
    return result

def package(fru_by_slot, assignments, fpga_id="fabric"):
    """Assignments select types explicitly; FRU names never imply compatibility.

    Unknown/unassigned/invalid modules are omitted, so they cannot be activated.
    No catalogue of undocumented Sinara identity signatures is invented.
    """
    modules = []
    for slot, kind in sorted(assignments.items()):
        if type(slot) is not int or not 1 <= slot <= 8 or kind not in TYPES:
            raise ValueError("unsupported slot/type assignment")
        if slot not in fru_by_slot:
            raise ValueError(f"slot {slot}: documented FRU evidence required")
        modules.append({"slot":slot, "type":kind, "identity":product(fru_by_slot[slot])})
    return {"sinara_fpga":{"id":fpga_id, "modules":modules}}
