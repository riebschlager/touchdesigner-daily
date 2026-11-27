"""Build mnmxmx-inspired toon shading inside TouchDesigner 2025+.

Run this file in a Text DAT (Run Script), or from the TD Textport:
    exec(compile(open('/absolute/path/build_toon_network.py').read(),
                 'build_toon_network.py', 'exec'))

Self-contained: no pip packages, downloads, or TouchDesignerAPI.tox required.
Uses op.TDAPI when installed, with a small standalone adapter otherwise.
Every invocation creates a new Base COMP; existing networks are never replaced.

Shader source/design:
https://github.com/mnmxmx/toon-shading
Pinned reference: cc36cd77f219b8663634c1c25df99a65cc944b22
Ports the lighting and inverted-hull outline, not the particle simulation.
"""
import td

SOURCE_URL = 'https://github.com/mnmxmx/toon-shading'
SOURCE_COMMIT = 'cc36cd77f219b8663634c1c25df99a65cc944b22'

VERTEX = r"""
uniform vec4 uStyle; // outline width, shading, flat shading, outline pass
out vec3 vNormal;
out vec3 vWorldPos;
void main()
{
    vec3 p = TDPos();
    vec3 n = normalize(TDNormal());
    // Outline width is measured in local SOP units.
    p += n * uStyle.x * uStyle.w;
    vec4 world = TDDeform(p);
    vWorldPos = world.xyz;
    vNormal = normalize(TDDeformNorm(n));
    gl_Position = TDWorldToProj(world);
}
"""

PIXEL = r"""
uniform vec4 uStyle;
uniform vec4 uBaseColor;
uniform vec4 uEdgeColor;
in vec3 vNormal;
in vec3 vWorldPos;
layout(location = 0) out vec4 fragColor;

vec3 hemisphere(vec3 n, vec3 direction, vec3 sky)
{
    vec3 ground = vec3(256.0, 246.0, 191.0) / 256.0;
    return mix(ground, sky, clamp(dot(n, normalize(direction)), 0.0, 1.0));
}
vec3 bandLight(vec3 n, vec3 direction, vec3 tint, vec2 thresholds)
{
    float d = clamp(dot(n, normalize(direction)), 0.0, 1.0);
    vec3 band = d < thresholds.x ? vec3(0.0, -0.1, 0.1)
              : d < thresholds.y ? vec3(-0.1, -0.2, 0.1)
              : vec3(1.0);
    return tint * band;
}
void main()
{
    if (uStyle.w > 0.5) {
        fragColor = TDOutputSwizzle(vec4(uEdgeColor.rgb, 1.0));
        return;
    }
    vec3 n = normalize(vNormal);
    if (uStyle.z > 0.5) {
        vec3 faceNormal = cross(dFdx(vWorldPos), dFdy(vWorldPos));
        if (dot(faceNormal, faceNormal) > 1e-12) {
            faceNormal = normalize(faceNormal);
            n = dot(faceNormal, n) < 0.0 ? -faceNormal : faceNormal;
        }
    }
    vec3 hemi = 0.56 * (
        hemisphere(n, vec3(-100.0, -100.0, 100.0), vec3(0.9, 0.8, 0.6)) +
        hemisphere(n, vec3(-100.0, 100.0, -100.0), vec3(0.9, 0.6, 0.7)));
    vec3 direct = bandLight(n, vec3(4.0, 6.0, 10.0),
                            vec3(0.02, 0.02, 0.0), vec2(0.3, 0.7))
                + bandLight(n, vec3(-5.0), vec3(0.0, 0.1, 0.1), vec2(0.5, 0.6));
    vec3 shaded = uBaseColor.rgb * min(vec3(1.0), hemi * 1.06) + direct;
    vec3 color = uStyle.y > 0.5 ? shaded : uBaseColor.rgb;
    fragColor = TDOutputSwizzle(vec4(clamp(color, 0.0, 1.0), 1.0));
}
"""

# TDAPI is an optional project utility, not part of TouchDesigner's standard API.
class _StandaloneTDAPI:
    @staticmethod
    def CreateOp(base, op_type, name, x=0, y=0):
        n = base.create(op_type, name)
        dx, dy = x - n.nodeX, y - n.nodeY
        for docked in n.docked:
            docked.nodeX += dx
            docked.nodeY += dy
        n.nodeX, n.nodeY = x, y
        n.viewer = True
        return n

    @staticmethod
    def GetParameterList(node):
        return [p.name for p in node.pars()]

    @staticmethod
    def CreateGeometryComp(base, name, input_op, x=0, y=0):
        api = _StandaloneTDAPI
        geo = api.CreateOp(base, td.geometryCOMP, name, x, y)
        # Only remove default contents of this newly created Geometry COMP.
        for child in list(geo.children):
            child.destroy()
        inlet = api.CreateOp(geo, td.inSOP, 'in1', 0, 0)
        outlet = api.CreateOp(geo, td.outSOP, 'out1', 220, 0)
        outlet.inputConnectors[0].connect(inlet)
        outlet.display = True
        outlet.render = True
        geo.inputConnectors[0].connect(input_op)
        return geo, inlet, outlet

    @staticmethod
    def CheckErrors(target, recurse=True):
        return target.errors(recurse=recurse)


def _api():
    try:
        return td.op.TDAPI
    except AttributeError:
        return _StandaloneTDAPI


def _par(node, name):
    """Fail with an actionable message instead of silently ignoring a mismatch."""
    p = getattr(node.par, name, None)
    if p is None:
        raise RuntimeError(
            '{} lacks parameter {!r}; available: {}'.format(
                node.path, name, ', '.join(p.name for p in node.pars())))
    return p


def _set(node, name, value):
    p = _par(node, name)
    if isinstance(value, str) and p.menuNames and value not in p.menuNames:
        raise RuntimeError('{}: {!r} not in {}'.format(p, value, p.menuNames))
    p.val = value


def _expr(node, name, expression):
    _par(node, name).expr = expression


def _uniform(mat, slot, name, values):
    _set(mat, 'vec{}name'.format(slot), name)
    for axis, value in zip('xyzw', values):
        parname = 'vec{}value{}'.format(slot, axis)
        if isinstance(value, str):
            _expr(mat, parname, value)
        else:
            _set(mat, parname, value)


def _controls(base):
    page = base.appendCustomPage('Toon')
    for name, label, default, lo, hi in [
        ('Outlinewidth', 'Outline Width (SOP Units)', 0.035, 0.0, 0.15),
        ('Speed', 'Rotation Speed', 12.0, -60.0, 60.0),
    ]:
        p = page.appendFloat(name, label=label)[0]
        p.default = default
        p.val = default
        p.min, p.max = lo, hi
        if name == 'Outlinewidth':
            p.clampMin = True
    for name, label, value in [
        ('Shading', 'Enable Shading', True),
        ('Flatshading', 'Flat Shading', False),
        ('Animate', 'Animate', True),
    ]:
        p = page.appendToggle(name, label=label)[0]
        p.default = value
        p.val = value
    colors = [
        ('Color1', 'Ring Color', (0.96, 0.37, 0.43)),
        ('Color2', 'Triangle Color', (0.20, 0.70, 0.82)),
        ('Color3', 'Hexagon Color', (0.98, 0.72, 0.25)),
        ('Color4', 'Small Ring Color', (0.61, 0.43, 0.84)),
        ('Edgecolor', 'Outline Color', (0.055, 0.045, 0.075)),
        ('Background', 'Background', (0.95, 0.92, 0.86)),
    ]
    for name, label, rgb in colors:
        for p, value in zip(page.appendRGB(name, label=label), rgb):
            p.default = value
            p.val = value
    for name, label, value in [('Width', 'Output Width', 1024),
                               ('Height', 'Output Height', 1024)]:
        p = page.appendInt(name, label=label)[0]
        p.default = value
        p.val = value
        p.min = 16
        p.clampMin = True


def build_toon_network(parent_path='/project1', name='toon_shading'):
    """Return a new Base COMP containing a complete four-object demo."""
    api = _api()
    parent = td.op(parent_path)
    if parent is None:
        raise ValueError('Parent does not exist: ' + parent_path)
    # Check available space before creating a component in an existing project.
    x = max((c.nodeX + c.nodeWidth for c in parent.children), default=-200) + 240
    base = api.CreateOp(parent, td.baseCOMP, name, x=x, y=0)
    base.store('source_url', SOURCE_URL)
    base.store('source_commit', SOURCE_COMMIT)
    _controls(base)

    vert = api.CreateOp(base, td.textDAT, 'toon_vertex', x=0, y=480)
    frag = api.CreateOp(base, td.textDAT, 'toon_pixel', x=240, y=480)
    vert.text, frag.text = VERTEX, PIXEL

    def material(name, color_index, outline, x, y):
        mat = api.CreateOp(base, td.glslMAT, name, x=x, y=y)
        # Introspect actual installed parameters before any assignments.
        if api is _StandaloneTDAPI:
            api.GetParameterList(mat)
        else:
            api.GetParameterList('glslMAT')
        old_dats = [mat.par.vdat.eval(), mat.par.pdat.eval()]
        _set(mat, 'vdat', mat.relativePath(vert))
        _set(mat, 'pdat', mat.relativePath(frag))
        # Remove only auto-created shader DATs, after replacing their references.
        for dat in old_dats:
            if dat is not None and dat not in (vert, frag) and dat.parent() == base:
                dat.destroy()
        _set(mat, 'cullface', 'frontfaces' if outline else 'backfaces')
        _set(mat, 'depthtest', 'on')
        _uniform(mat, 0, 'uStyle', [
            'parent().par.Outlinewidth', 'parent().par.Shading',
            'parent().par.Flatshading', float(outline)])
        _uniform(mat, 1, 'uBaseColor',
                 ['parent().par.Color{}{}'.format(color_index, c) for c in 'rgb'] + [1.0])
        _uniform(mat, 2, 'uEdgeColor',
                 ['parent().par.Edgecolor' + c for c in 'rgb'] + [1.0])
        return mat

    outline_mat = material('outline_mat', 1, True, 500, 480)
    geometries = []
    # Smooth polygon toruses keep the inverted hull closed. Coarse major rings
    # reproduce the original demo's triangular/hexagonal shapes.
    specs = [
        ('ring', 40, 20, -1.30, 1.25, 20, 0),
        ('triangle', 3, 12, 1.30, 1.25, 30, 18),
        ('hexagon', 6, 12, -1.30, -1.25, 15, 0),
        ('small_ring', 32, 16, 1.30, -1.25, 35, 20),
    ]
    for i, (label, cols, rows, tx, ty, rx, rz) in enumerate(specs):
        y = -i * 300
        shape = api.CreateOp(base, td.torusSOP, label + '_shape', 0, y)
        _set(shape, 'type', 'poly')
        _set(shape, 'orient', 'z')
        _set(shape, 'radx', 0.78)
        _set(shape, 'rady', 0.23)
        _set(shape, 'rows', rows)
        _set(shape, 'cols', cols)
        source = api.CreateOp(base, td.nullSOP, label + '_SOP', 240, y)
        source.inputConnectors[0].connect(shape)
        mat = material(label + '_mat', i + 1, False, 500, y - 130)
        for outline, gx in [(True, 500), (False, 750)]:
            geo, _, _ = api.CreateGeometryComp(
                base, label + ('_outline' if outline else '_surface'),
                input_op=source, x=gx, y=y)
            geo.viewer = True
            _set(geo, 'material', geo.relativePath(outline_mat if outline else mat))
            _set(geo, 'tx', tx)
            _set(geo, 'ty', ty)
            _set(geo, 'rx', rx)
            _set(geo, 'rz', rz)
            # Matching expressions ensure hull and surface never separate.
            _expr(geo, 'ry', '{} + (absTime.seconds * parent().par.Speed '
                  'if parent().par.Animate else 0)'.format(i * 25))
            geometries.append(geo)

    camera = api.CreateOp(base, td.cameraCOMP, 'camera', 1000, 480)
    _set(camera, 'tz', 10.0)
    _set(camera, 'projection', 'ortho')
    _set(camera, 'orthowidth', 6.2)
    render = api.CreateOp(base, td.renderTOP, 'render', 1000, 0)
    _set(render, 'camera', render.relativePath(camera))
    _set(render, 'geometry', ' '.join(render.relativePath(g) for g in geometries))
    _set(render, 'lights', '')
    _set(render, 'outputresolution', 'custom')
    _expr(render, 'resolutionw', 'parent().par.Width')
    _expr(render, 'resolutionh', 'parent().par.Height')
    _set(render, 'antialias', 'aa4')
    for channel in 'rgb':
        _expr(render, 'bgcolor' + channel, 'parent().par.Background' + channel)
    _set(render, 'bgcolora', 1.0)
    output = api.CreateOp(base, td.nullTOP, 'OUT_TOON', 1250, 0)
    output.inputConnectors[0].connect(render)
    out = api.CreateOp(base, td.outTOP, 'out1', 1500, 0)
    out.inputConnectors[0].connect(output)

    readme = api.CreateOp(base, td.textDAT, 'README', 750, 480)
    readme.text = (
        'TOON SHADING\n' + SOURCE_URL + '\nReference commit: ' + SOURCE_COMMIT +
        '\n\nSelect this Base COMP and open its Toon custom parameter page.\n'
        'View OUT_TOON. out1 exposes the render outside this component.\n'
        'Edit toon_vertex / toon_pixel to modify all materials together.\n'
        'Lighting is computed in GLSL; no Light COMP is needed.\n'
        'Width and Height default to 1024 for Non-Commercial compatibility.\n'
        'Disable Animate for a static reference pose (this resets rotation).\n'
        '\nUSE YOUR OWN MESH\n'
        'Place a closed polygon SOP with smooth point normals at this level.\n'
        'Connect it to ring_SOP instead of ring_shape. Both Geometry COMPs\n'
        'will then use it. Adjust their matching transforms as needed.\n'
        'For sharp edges, supply averaged normals for outline extrusion;\n'
        'use Flat Shading to recover faceted surface lighting.\n'
        'Hide/delete the other three pairs to make a single-object scene.\n'
        '\nSCOPE\n'
        'Preserves the source lighting constants, thresholds and hull method.\n'
        'Uses TD world-space normals and local normal extrusion. The source\n'
        'particle simulation, custom edge-only normals and postprocess are\n'
        'not reproduced. Outline width depends on mesh scale and distance.\n'
        'Shaders use TDPos/TDNormal and target TouchDesigner 2025+.\n'
    )
    # Delay diagnostics so TouchDesigner's error cache has updated.
    checker = api.CreateOp(base, td.textDAT, 'check_network', 1250, 480)
    checker.text = (
        "def check():\n"
        "    b = me.parent()\n"
        "    b.op('OUT_TOON').cook(force=True)\n"
        "    errors = b.errors(recurse=True)\n"
        "    print('Toon diagnostics:', b.path, errors or 'No operator errors')\n"
        "    return errors\n"
    )
    td.run("op(args[0]).module.check()", checker.path, delayFrames=3)
    print('Created:', base.path, '| Output:', output.path)
    return base


# Text DATs use their operator path as __name__ when Run Script is invoked.
if __name__ == '__main__' or __name__.startswith('/'):
    toon_network = build_toon_network()
