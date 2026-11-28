#!/usr/bin/env python3
"""Edit the `images:` block of a Kustomize overlay (used by the GitHub Actions pipeline).

  set-images.py set  <kustomization.yaml> <registry-prefix> <tag>
      point food-delivery/<service> at <registry-prefix>/food-delivery-<service>:<tag>
  set-images.py copy <source kustomization.yaml> <target kustomization.yaml>
      copy the images block from one environment to another (promotion)
  set-images.py print <kustomization.yaml>
      print the registry images as GitHub Actions outputs (frontend=..., menu_service=..., order_service=..., tag=...)

Prints the resulting tag. Only the images block is rewritten; the rest of the file is kept as is.
"""
import re
import sys

SERVICES = ["frontend", "menu-service", "order-service"]
BLOCK = re.compile(r"^images:\n(?:(?:[ \t-].*)?\n)*?(?=^\S|\Z)", re.M)


def read(path):
    with open(path) as f:
        return f.read()


def images_block(text, path):
    m = BLOCK.search(text)
    if not m:
        sys.exit(f"{path}: no top-level 'images:' block found")
    return m


def render(entries):
    out = ["images:"]
    for e in entries:
        out.append(f"  - name: {e['name']}")
        if e.get("newName"):
            out.append(f"    newName: {e['newName']}")
        out.append(f"    newTag: {e['newTag']}")
    return "\n".join(out) + "\n\n"


def parse(block):
    entries, cur = [], None
    for line in block.splitlines()[1:]:
        m = re.match(r"\s*-\s*name:\s*(\S+)", line)
        if m:
            cur = {"name": m.group(1)}; entries.append(cur); continue
        m = re.match(r"\s*(newName|newTag):\s*(\S+)", line)
        if m and cur is not None:
            cur[m.group(1)] = m.group(2).strip("\"'")
    return entries


def write_block(path, text, match, entries):
    with open(path, "w") as f:
        f.write(text[:match.start()] + render(entries) + text[match.end():].lstrip("\n"))


def main():
    if len(sys.argv) == 5 and sys.argv[1] == "set":
        _, _, path, prefix, tag = sys.argv
        text = read(path); m = images_block(text, path)
        entries = [{"name": f"food-delivery/{s}", "newName": f"{prefix.rstrip('/')}/food-delivery-{s}", "newTag": tag} for s in SERVICES]
        write_block(path, text, m, entries); print(tag)
    elif len(sys.argv) == 4 and sys.argv[1] == "copy":
        _, _, src, dst = sys.argv
        entries = parse(images_block(read(src), src).group(0))
        if len(entries) != len(SERVICES) or any("newTag" not in e for e in entries):
            sys.exit(f"{src}: unexpected images block: {entries}")
        text = read(dst); write_block(dst, text, images_block(text, dst), entries); print(entries[0]["newTag"])
    elif len(sys.argv) == 3 and sys.argv[1] == "print":
        path = sys.argv[2]
        entries = parse(images_block(read(path), path).group(0))
        if any(not e.get("newName") for e in entries):
            sys.exit(f"{path}: these images are not in a registry yet (built locally). Deploy them through the pipeline first.")
        for e in entries:
            print(f"{e['name'].split('/', 1)[1].replace('-', '_')}={e['newName']}:{e['newTag']}")
        print(f"tag={entries[0]['newTag']}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
