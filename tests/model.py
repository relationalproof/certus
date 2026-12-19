"""Independent oracle. Track dirty slots instead of generation counters."""

def oracle(slots, budget, lines):
    epoch = 0
    listed = False
    dirty = set()
    decisions = bytearray()
    for line in lines:
        match line.split():
            case ["snapshot"]:
                epoch += 1
                dirty.clear()
                listed = ok = True
            case ["navigate"]:
                epoch += 1
                listed = False
                ok = True
            case ["replace", index]:
                ok = int(index) < slots
                if ok:
                    dirty.add(int(index))
            case ["click", requested, index]:
                ok = (listed and int(requested) == epoch and int(index) < slots
                      and int(index) not in dirty and budget > 0)
                if ok:
                    budget -= 1
            case _:
                raise ValueError(line)
        decisions.append(43 if ok else 45)
    return decisions + f"\nepoch={epoch} budget={budget}\n".encode()
