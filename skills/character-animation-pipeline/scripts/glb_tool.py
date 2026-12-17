"""Look inside GLB files, or merge clips that share a skeleton. Needs only the Python standard library.

python glb_tool.py inspect model.glb [more.glb ...]
python glb_tool.py merge out.glb Idle=idle.glb Angry=angry.glb
"""
import json
import struct
import sys


def load(path):
    b = open(path, "rb").read()
    if b[:4] != b"glTF":
        raise SystemExit(f"{path} is not a binary glTF file")
    n = struct.unpack("<I", b[12:16])[0]
    j, rest = json.loads(b[20:20 + n]), b[20 + n:]
    size = struct.unpack("<I", rest[:4])[0] if rest else 0
    return j, rest[8:8 + size]


def inspect(path):
    j, _ = load(path)
    tri = sum(j["accessors"][p["indices"]]["count"] // 3 for m in j.get("meshes", []) for p in m["primitives"] if "indices" in p)
    morphs = sum(len(p.get("targets", [])) for m in j.get("meshes", []) for p in m["primitives"])
    anims = []
    for a in j.get("animations", []):
        end = max(j["accessors"][s["input"]].get("max", [0])[0] for s in a["samplers"])
        anims.append(f"{a.get('name', '?')} {end:.2f}s")
    print(f"{path}\n  meshes={len(j.get('meshes', []))} triangles={tri} textures={len(j.get('images', []))}"
          f" skins={len(j.get('skins', []))} joints={max((len(s['joints']) for s in j.get('skins', [])), default=0)}"
          f" morph_targets={morphs}\n  animations: {', '.join(anims) or 'none'}")
    if not j.get("meshes"):
        print("  NOTE: skeleton/animation only. There is no visible character in this file.")
    if j.get("extensionsRequired"):
        print("  requires:", ", ".join(j["extensionsRequired"]))


def merge(out, pairs):
    names = [p.split("=", 1) for p in pairs]
    J, B = load(names[0][1])
    B, J["animations"] = bytearray(B), J["animations"][:1]
    J["animations"][0]["name"] = names[0][0]

    def skeleton(j):
        return [(n.get("name"), n.get("children")) for n in j["nodes"]]
    for label, path in names[1:]:
        j, b = load(path)
        if skeleton(j) != skeleton(J):
            raise SystemExit(f"{path} has a different skeleton; retarget it first")
        B += b"\0" * (-len(B) % 4)
        offset, views, accs = len(B), len(J["bufferViews"]), len(J["accessors"])
        B += b
        for v in j["bufferViews"]:
            v["byteOffset"] = v.get("byteOffset", 0) + offset
        for a in j["accessors"]:
            if "bufferView" in a:
                a["bufferView"] += views
        J["bufferViews"] += j["bufferViews"]
        J["accessors"] += j["accessors"]
        clip = j["animations"][0]
        clip["name"] = label
        for s in clip["samplers"]:
            s["input"] += accs
            s["output"] += accs
        J["animations"].append(clip)
    B += b"\0" * (-len(B) % 4)
    J["buffers"][0]["byteLength"] = len(B)
    text = json.dumps(J, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    with open(out, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(B)))
        f.write(struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(B), b"BIN\0") + B)
    inspect(out)


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "inspect":
        for p in sys.argv[2:]:
            inspect(p)
    elif len(sys.argv) >= 4 and sys.argv[1] == "merge":
        merge(sys.argv[2], sys.argv[3:])
    else:
        raise SystemExit(__doc__)
