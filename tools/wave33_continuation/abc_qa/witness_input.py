"""R26-A supplementary pair. Correct only a tied M1 wick, not the close."""
from series import BASE, minutes
from scope26 import HERE, QA, digest, json, manifest


def witness(d):
    for b in minutes("B_only", d):
        if b.t == BASE + 21*300 + 240:
            yield b._replace(h=145.01) if d == 1 else b._replace(l=254.99)
        else:
            yield b


def lock():
    yield from manifest()
    for path in (HERE/"path26.py", HERE/"check26.py", HERE/"witness_input.py",
                 QA/"first.json", QA/"SUPPLEMENT.md"):
        yield digest(path.read_text(encoding="utf-8-sig"))+"  "+path.name
    for d in (1,-1):
        yield digest(json.dumps(list(witness(d))))+f"  supplemental-{d}"


if __name__ == "__main__":
    print("\n".join(lock()))
