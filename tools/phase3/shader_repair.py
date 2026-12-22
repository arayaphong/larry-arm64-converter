"""Restore the known dummy shaders in a private, disposable code-import stage."""

from collections import Counter
from pathlib import Path
import re

from PIL import Image

# Resources/unity_builtin_extra, verified in Editor 6000.3.28f1.
BUILTIN = "0000000000000000f000000000000000"
STANDARD = {
    "Unlit/Texture": 10752,
    "Unlit/Transparent": 10750,
    "Transparent/Diffuse": 30,
    "Particles/Additive": 200,
    "Particles/Additive (Soft)": 202,
    "Particles/Alpha Blended": 203,
}
SCROLL = "Mobile/Texture + Texture (Both Additive) with UV Scrolling"
TINTED = "Mobile/Texture x Texture (Blend Additive) with UV Scrolling"
EFFECTS = {SCROLL: "Scroll", TINTED: "Scroll", "ElectricityVertAnim": "Arc",
           "ElectricityVertAnimGlow": "Glow"}
ALPHA = {"Unlit/Transparent", "Transparent/Diffuse", "Sprite/Vertex Colored",
         "Sprite/Vertex Colored, Fast", "Mobile/Particles/Additive",
         "Mobile/Particles/Alpha Blended", "Transparent/VertexLit",
         "Particles/Additive", "Particles/Additive (Soft)", "Particles/Alpha Blended"}
ALPHA.update(f"builtin/{n}" for n in (10750, 10721, 200, 202, 203, 30))
MARKER = "//DummyShaderTextExporter"
POINTER = re.compile(r"m_Shader:\s*\{?fileID: (\d+),?\s+guid: ([a-f0-9]{32}),?\s+type: (\d)\}?")


def guid(meta):
    value, = re.findall(r"^guid: ([a-f0-9]{32})$", meta.read_text(), re.MULTILINE)
    return value


def effect_source(name, source):
    header = source.split(MARKER)[0].rstrip()
    kind = EFFECTS[name]
    body = Path(__file__).with_name(kind + ".cginc").read_text()
    required = set(re.findall(r"\b_\w+", body)) - {"_Time", "_MainTex_ST", "_AdditiveTex_ST"}
    if name == SCROLL:
        required.remove("_Color")
    if not required <= set(re.findall(r"^\s*(_\w+)\s*\(", header, re.MULTILINE)):
        raise ValueError(f"missing effect properties in {name}")
    render = "Overlay" if kind == "Glow" else "Transparent"
    projector = "True" if kind == "Scroll" else "False"
    mask = "RGB" if kind == "Scroll" else "RGBA"
    define = "#define SCROLL_TINT 1" if name == TINTED else ""
    return f'''{header}
SubShader {{
    Tags {{ "Queue"="Transparent" "RenderType"="{render}" "IgnoreProjector"="{projector}" }}
    Pass {{
        Cull Off
        ZWrite Off
        Blend One One
        ColorMask {mask}
        CGPROGRAM
        #pragma vertex vert
        #pragma fragment frag
        #include "UnityCG.cginc"
{define}
{body}
        ENDCG
    }}
}}
}}
'''


def modernize_glass(source):
    # Unity supplies gray even when an unassigned cube declares a black
    # default. The only user is an editor marker with no reflection map.
    texgen = '"skybox" { TexGen CubeReflect }'
    base, sep, tail = source.rpartition("\n Pass {")
    if (not sep or base.count("\n Pass {") != 1 or base.count(texgen) != 1
            or "Blend SrcAlpha OneMinusSrcAlpha" not in base
            or "Blend One One" not in tail
            or "SetTexture [_Reflections] { Matrix [_Reflection] combine texture }" not in tail):
        raise ValueError("unexpected Glass pass")
    return base.replace(texgen, '"black" {}') + "\n}\n}\n"


def builtin_id(name, material, data):
    # Match the existing unlit Larry poses. The splash fade instead animates
    # _Color.a, which Unlit/Transparent would silently discard.
    if name == "Transparent/Diffuse" and material.stem.startswith(("Larry", "BlackHoleDeath")):
        if "second: {r: 0.5019608, g: 0.5019608, b: 0.5019608, a: 1}" not in data:
            raise ValueError(f"unexpected sprite tint in {material.name}")
        return 10750
    return STANDARD[name]


def repair_shaders(assets):
    shaders, changes, removed = {}, {}, {}
    counts = Counter()
    effects, modernized = [], []
    for path in sorted(assets.rglob("*.shader")):
        source = path.read_text()
        declaration = re.match(r'Shader "([^"]+)"', source)
        if not declaration:
            raise ValueError(f"unknown shader declaration in {path}")
        name = declaration[1]
        key = guid(Path(str(path) + ".meta"))
        if key in shaders or name in shaders.values():
            raise ValueError(f"duplicate shader {name}")
        shaders[key] = name
        if name == "Glass" and "TexGen CubeReflect" in source:
            changes[path] = modernize_glass(source).encode()
            modernized.append(name)
        if MARKER not in source:
            continue
        if source.count(MARKER) != 1 or "#pragma surface surf Lambert" not in source:
            raise ValueError(f"unrecognized placeholder in {path}")
        if name in STANDARD:
            removed[key] = path
        elif name in EFFECTS:
            changes[path] = effect_source(name, source).encode()
            effects.append(name)
        else:
            raise ValueError(f"unknown dummy shader {name}")

    textures = {guid(meta): meta for meta in assets.rglob("*.png.meta")}
    alpha = set()
    for path in sorted(assets.rglob("*.mat")):
        data = path.read_bytes()
        text = data.decode()
        match = POINTER.search(text)
        if not match or len(POINTER.findall(text)) != 1:
            raise ValueError(f"invalid shader pointer in {path}")
        local, key, kind = match.groups()
        if key == BUILTIN and kind == "0" and int(local) in {7, 10721, *STANDARD.values()}:
            name = "builtin/" + local
        elif (local, kind) == ("4800000", "3") and key in shaders:
            name = shaders[key]
        else:
            raise ValueError(f"unknown shader reference in {path}")
        if name == "Glass" and name in modernized:
            empty = r"name: _Reflections\s+second:\s+m_Texture: \{fileID: 0\}"
            if path.stem != "NavMeshTesting" or not re.search(empty, text):
                raise ValueError(f"unexpected reflection binding in {path}")
        counts[name] += 1
        if key in removed:
            target = builtin_id(name, path, text)
            replacement = f"m_Shader: {{fileID: {target}, guid: {BUILTIN}, type: 0}}"
            changes[path] = data.replace(match[0].encode(), replacement.encode())
        if name in ALPHA:
            for texture in re.findall(r"m_Texture: \{fileID: 2800000, guid: ([a-f0-9]{32}), type: 3\}", text):
                if texture not in textures:
                    raise ValueError(f"unknown texture reference in {path}")
                alpha.add(textures[texture])

    fixed = []
    for meta in sorted(alpha):
        data = meta.read_bytes()
        if b"  alphaUsage: 0" not in data:
            continue
        with Image.open(meta.with_suffix("")) as image:
            if "A" not in image.getbands() or image.getchannel("A").getextrema() == (255, 255):
                continue
        changes[meta], n = re.subn(rb"^  alphaUsage: 0(?=\r?$)", b"  alphaUsage: 1", data, flags=re.MULTILINE)
        if n != 1:
            raise ValueError(f"unexpected alpha settings in {meta}")
        fixed.append(meta.name)

    if "Particles/Additive" in {shaders[k] for k in removed}:
        script = assets / "Scripts/Assembly-CSharp/MaterialTintAnim.cs"
        old = b'Shader.Find("Particles/Additive")'
        data = script.read_bytes()
        if data.count(old) != 1:
            raise ValueError("unexpected additive shader lookup")
        changes[script] = data.replace(old, b'Shader.Find("Legacy Shaders/Particles/Additive")')

    # Never discard a shader while an exported object still refers to it.
    if removed:
        refs = re.compile(b"|".join(key.encode() for key in removed))
        for path in assets.rglob("*"):
            if path.suffix in {".unity", ".prefab", ".asset", ".mat", ".anim", ".controller", ".playable"}:
                if refs.search(changes[path] if path in changes else path.read_bytes()):
                    raise ValueError(f"remaining shader reference in {path}")
    report = {"materialCounts": dict(counts), "shaderCount": len(shaders),
              "replacedWithBuiltin": sorted(shaders[k] for k in removed),
              "restoredEffects": effects, "modernized": modernized,
              "changedMaterials": sum(p.suffix == ".mat" for p in changes), "enabledAlpha": fixed}
    for path, data in changes.items():
        path.write_bytes(data)
    for path in removed.values():
        path.unlink()
        Path(str(path) + ".meta").unlink()
    return report
