"""Full 45 s film, 1080x1920, 30 fps. Blender 4.2+.
Run test through render.yml, or open in Blender and press Ctrl+F12."""
import bpy, bmesh, math, os, random
from mathutils import Vector, Matrix

random.seed(4)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete()
sc = bpy.context.scene
FPS, END = 30, 1350


def mat(name, color, rough=0.5, emit=0.0, metal=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*color, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    b.inputs['Emission Color'].default_value = (*color, 1)
    b.inputs['Emission Strength'].default_value = emit
    return m


def obj(name, bm, material, smooth=True):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(material)
    for p in me.polygons:
        p.use_smooth = smooth
    o = bpy.data.objects.new(name, me)
    sc.collection.objects.link(o)
    return o


def box(size, loc, material, bevel=0.03):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    o = obj('box', bm, material, smooth=False)
    o.location = loc
    if bevel:
        mod = o.modifiers.new('bevel', 'BEVEL')
        mod.width, mod.segments = bevel, 3
    return o


def ball(bm, center, r, scale=(1, 1, 1)):
    mtx = Matrix.Translation(center) @ Matrix.Diagonal((*scale, 1))
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=r, matrix=mtx)


def capsule(bm, a, b, r1, r2):
    a, b = Vector(a), Vector(b)
    d = b - a
    rot = d.to_track_quat('Z', 'Y').to_matrix().to_4x4()
    bmesh.ops.create_cone(bm, cap_ends=False, segments=24, radius1=r1, radius2=r2,
                          depth=d.length, matrix=Matrix.Translation((a + b) / 2) @ rot)
    ball(bm, a, r1)
    ball(bm, b, r2)


# ---------- skeleton (character faces +Y) ----------
BONES = {  # name: (head, tail, parent, radius at head, radius at tail)
    'hips': ((0, 0, 0.98), (0, 0, 1.15), None, 0.11, 0.09),
    'chest': ((0, 0, 1.15), (0, 0, 1.52), 'hips', 0.09, 0.13),
    'head': ((0, 0, 1.52), (0, 0, 1.86), 'chest', 0.05, 0.05),
}
for s, x in (('L', -1), ('R', 1)):
    BONES['thigh' + s] = ((0.11 * x, 0, 0.98), (0.11 * x, 0.04, 0.52), 'hips', 0.085, 0.065)
    BONES['shin' + s] = ((0.11 * x, 0.04, 0.52), (0.11 * x, 0, 0.08), 'thigh' + s, 0.065, 0.045)
    BONES['upper' + s] = ((0.2 * x, 0, 1.46), (0.27 * x, -0.04, 1.16), 'chest', 0.065, 0.05)
    BONES['fore' + s] = ((0.27 * x, -0.04, 1.16), (0.3 * x, 0, 0.87), 'upper' + s, 0.05, 0.038)

arm_data = bpy.data.armatures.new('rig')
rig = bpy.data.objects.new('rig', arm_data)
sc.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode='EDIT')
for n, (h, t, parent, _, _) in BONES.items():
    b = arm_data.edit_bones.new(n)
    b.head, b.tail, b.roll = h, t, 0
    if parent:
        b.parent = arm_data.edit_bones[parent]
bpy.ops.object.mode_set(mode='OBJECT')

skin = mat('skin', (0.82, 0.84, 0.9), 0.35)
dark = mat('dark', (0.01, 0.01, 0.02), 0.2)
shoe = mat('shoe', (0.8, 0.08, 0.05), 0.4)


def bind(o, bone):
    o.vertex_groups.new(name=bone).add(range(len(o.data.vertices)), 1.0, 'REPLACE')
    o.modifiers.new('rig', 'ARMATURE').object = rig
    o.parent = rig


for n, (h, t, _, r1, r2) in BONES.items():
    bm = bmesh.new()
    capsule(bm, h, t, r1, r2)
    if n == 'head':
        ball(bm, (0, 0, 1.75), 0.21, (1, 0.95, 1.05))
    if n.startswith('fore'):
        ball(bm, t, 0.058)
    bind(obj(n, bm, skin), n)
for x in (-0.075, 0.075):
    bm = bmesh.new()
    ball(bm, (x, 0.19, 1.78), 0.032, (1, 0.6, 1.3))
    bind(obj('eye', bm, dark), 'head')


def empty(name, loc=(0, 0, 0)):
    e = bpy.data.objects.new(name, None)
    sc.collection.objects.link(e)
    e.location = loc
    return e


targets = {}
for s in 'LR':
    for limb, bone in (('foot', 'shin'), ('hand', 'fore')):
        t = targets[limb + s] = empty(limb + s)
        c = rig.pose.bones[bone + s].constraints.new('IK')
        c.target, c.chain_count = t, 2
    bm = bmesh.new()
    ball(bm, (0, 0.07, -0.02), 0.08, (0.9, 1.7, 0.7))
    obj('shoe', bm, shoe).parent = targets['foot' + s]

phone = box((0.11, 0.025, 0.2), (0, 0.04, 0.08), dark, 0.012)
phone.parent = targets['handR']
screen_mat = mat('screen', (0.05, 0.45, 1.0), 0.2, 3.0)
screen = box((0.095, 0.004, 0.175), (0, 0.025, 0.08), screen_mat, 0)
screen.parent = targets['handR']

# ---------- street ----------
box((40, 60, 0.1), (0, 10, -0.06), mat('walk', (0.32, 0.3, 0.28), 0.8), 0)
box((5, 60, 0.02), (4.2, 10, 0), mat('road', (0.035, 0.035, 0.04), 0.6), 0)
for i in range(20):
    box((0.12, 1.4, 0.01), (4.2, -12 + i * 3, 0.015), mat('line', (0.8, 0.75, 0.5), 0.6), 0)
glass = mat('glass', (0.08, 0.16, 0.25), 0.05, 0, 0.8)
trim = mat('trim', (0.75, 0.72, 0.66), 0.6)
walls = [mat('w%d' % i, c, 0.75) for i, c in enumerate(
    [(0.55, 0.2, 0.12), (0.72, 0.55, 0.3), (0.18, 0.3, 0.36), (0.6, 0.6, 0.58)])]
for side, face in ((-4.5, 1), (9, -1)):
    for i in range(10):
        y, h = -8 + i * 4.2, random.uniform(5, 10)
        box((3, 4, h), (side, y, h / 2), random.choice(walls))
        front = side + 1.52 * face
        box((0.6, 3.4, 0.12), (front + 0.2 * face, y, 2.6), shoe)
        box((0.06, 3.2, 2.0), (front, y, 1.2), glass)
        for level in range(int((h - 3) // 1.4)):
            for dy in (-1.1, 0, 1.1):
                box((0.08, 0.75, 0.95), (front, y + dy, 3.6 + level * 1.4), trim)
                box((0.1, 0.62, 0.82), (front, y + dy, 3.6 + level * 1.4), glass, 0.005)


def car(y, color):
    paint = mat('paint', color, 0.15, 0, 0.6)
    parts = [box((1.7, 3.6, 0.6), (4.2, y, 0.65), paint, 0.22),
             box((1.5, 1.9, 0.55), (4.2, y - 0.2, 1.18), glass, 0.25)]
    for dx in (-0.85, 0.85):
        for dy in (-1.15, 1.15):
            bm = bmesh.new()
            bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=0.36, radius2=0.36,
                                  depth=0.25, matrix=Matrix.Rotation(math.pi / 2, 4, 'Y'))
            w = obj('wheel', bm, dark, smooth=False)
            w.location = (4.2 + dx, y + dy, 0.36)
            parts.append(w)
    return parts


car(9, (0.02, 0.12, 0.5))
moving = car(-6, (0.6, 0.03, 0.02))

# ---------- sky with drifting clouds, sun ----------
world = sc.world = bpy.data.worlds.new('sky')
world.use_nodes = True
N, L = world.node_tree.nodes, world.node_tree.links
coord = N.new('ShaderNodeTexCoord')
mapping = N.new('ShaderNodeMapping')
noise = N.new('ShaderNodeTexNoise')
ramp = N.new('ShaderNodeValToRGB')
noise.inputs['Scale'].default_value = 2.2
noise.inputs['Detail'].default_value = 12
noise.inputs['Roughness'].default_value = 0.65
mapping.inputs['Scale'].default_value = (1, 1, 2.5)
ramp.color_ramp.elements[0].position = 0.48
ramp.color_ramp.elements[0].color = (0.13, 0.36, 0.8, 1)
ramp.color_ramp.elements[1].position = 0.68
ramp.color_ramp.elements[1].color = (0.95, 0.96, 1, 1)
L.new(coord.outputs['Generated'], mapping.inputs['Vector'])
L.new(mapping.outputs['Vector'], noise.inputs['Vector'])
L.new(noise.outputs['Fac'], ramp.inputs['Fac'])
L.new(ramp.outputs['Color'], N['Background'].inputs['Color'])
N['Background'].inputs['Strength'].default_value = 0.8

sun = bpy.data.lights.new('sun', 'SUN')
sun.energy, sun.color, sun.angle = 3.5, (1.0, 0.9, 0.75), 0.03
so = bpy.data.objects.new('sun', sun)
sc.collection.objects.link(so)
so.rotation_euler = (math.radians(48), math.radians(28), 0)

# ---------- trees, lamps, benches, pedestrians ----------
bark = mat('bark', (0.09, 0.045, 0.02), 0.9)
leaves = [mat('leaf%d' % i, c, 0.7) for i, c in enumerate([(0.04, 0.22, 0.03), (0.09, 0.3, 0.04), (0.02, 0.15, 0.05)])]
for i in range(9):
    y = -6 + i * 4.3
    bm = bmesh.new()
    capsule(bm, (1.35, y, 0), (1.35, y, 1.7), 0.11, 0.06)
    obj('trunk', bm, bark)
    for j in range(14):
        bm = bmesh.new()
        ball(bm, (1.35 + random.uniform(-0.45, 0.45), y + random.uniform(-0.45, 0.45),
                  2.1 + random.uniform(-0.35, 0.55)), random.uniform(0.22, 0.4))
        obj('crown', bm, random.choice(leaves))
    bm = bmesh.new()
    capsule(bm, (-2.75, y + 2, 0), (-2.75, y + 2, 3.1), 0.05, 0.035)
    capsule(bm, (-2.75, y + 2, 3.1), (-2.3, y + 2, 3.15), 0.035, 0.035)
    ball(bm, (-2.3, y + 2, 3.08), 0.11)
    obj('lamp', bm, dark)
    box((0.5, 1.4, 0.08), (-2.2, y, 0.48), bark)
    box((0.08, 1.4, 0.45), (-2.45, y, 0.78), bark)
for i in range(60):
    box((2.9, 0.015, 0.004), (-1.2, -10 + i * 0.7, -0.008), dark, 0)

# ---------- sets ----------
RX, GX = 60.0, -60.0          # living room and globe are far from the street
wood = mat('wood', (0.16, 0.08, 0.04), 0.5)
sofa = mat('sofa', (0.35, 0.04, 0.07), 0.9)
wall = mat('wall', (0.18, 0.2, 0.32), 0.9)
box((9, 8, 0.1), (RX, 1, -0.05), wood, 0)
box((9, 0.2, 4), (RX, -1.6, 2), wall, 0)
for dx in (-4.5, 4.5):
    box((0.2, 8, 4), (RX + dx, 1, 2), wall, 0)
box((2.0, 0.8, 0.45), (RX, -0.15, 0.32), sofa, 0.12)
box((2.0, 0.28, 1.0), (RX, -0.62, 0.75), sofa, 0.12)
for dx in (-1.1, 1.1):
    box((0.25, 0.9, 0.7), (RX + dx, -0.2, 0.4), sofa, 0.1)
box((0.9, 0.5, 0.75), (RX - 2.6, -0.8, 0.38), wood)
box((0.6, 0.3, 0.12), (RX - 2.6, -0.8, 0.82), dark)
led = mat('led', (0.02, 1, 0.2), 0.3, 6)
box((0.08, 0.04, 0.05), (RX - 2.6, -0.64, 0.82), led, 0)
tvmat = mat('tv', (0.05, 0.2, 0.6), 0.2, 1.5)
box((2.0, 0.1, 1.15), (RX + 1.9, -1.45, 2.0), dark)
box((1.85, 0.02, 1.02), (RX + 1.9, -1.38, 2.0), tvmat, 0)
box((1.3, 0.7, 0.75), (RX + 2.7, -0.7, 0.38), wood)
pcmat = mat('pc', (0.05, 0.35, 0.8), 0.2, 1.5)
box((0.8, 0.08, 0.52), (RX + 2.7, -0.85, 1.1), dark)
box((0.72, 0.01, 0.44), (RX + 2.7, -0.8, 1.1), pcmat, 0)
reporter = [box((0.34, 0.01, 0.35), (RX + 1.9, -1.36, 1.7), mat('suit', (0.02, 0.03, 0.1), 0.6), 0.08)]
bm = bmesh.new()
ball(bm, (RX + 1.9, -1.36, 2.05), 0.16, (1, 0.15, 1.1))
reporter.append(obj('rhead', bm, skin))
lamp = bpy.data.lights.new('lamp', 'AREA')
lamp.energy, lamp.color, lamp.size = 80, (1, 0.75, 0.5), 2
lo = bpy.data.objects.new('lamp', lamp)
sc.collection.objects.link(lo)
lo.location = (RX, 1.5, 3.2)

# city crowd and signs
signmat = mat('sign', (0.05, 0.8, 1), 0.3, 4)
for i in range(6):
    box((0.15, 1.8, 0.7), (-2.75 if i % 2 else 7.25, i * 4.0, 2.9), signmat)
crowd = []
for i in range(12):
    bm = bmesh.new()
    for sx in (-0.11, 0.11):
        capsule(bm, (sx, 0, 0.08), (sx, 0, 0.95), 0.05, 0.08)
        capsule(bm, (sx * 2, 0, 1.45), (sx * 2.4, 0.15, 1.15), 0.06, 0.045)
        capsule(bm, (sx * 2.4, 0.15, 1.15), (sx * 0.4, 0.38, 1.3), 0.045, 0.035)
    capsule(bm, (0, 0, 0.95), (0, 0, 1.5), 0.11, 0.13)
    ball(bm, (0, 0, 1.75), 0.21)
    p = obj('person', bm, mat('p%d' % i, [(0.9, 0.55, 0.1), (0.1, 0.6, 0.3), (0.8, 0.15, 0.3), (0.2, 0.3, 0.8)][i % 4], 0.5))
    p.location = (random.uniform(-2.3, 1.4), random.uniform(-1, 13), 0)
    p.rotation_euler.z = random.uniform(0, 6.3)
    crowd.append((p, p.location.copy(), p.rotation_euler.z))

# globe
bm = bmesh.new()
ball(bm, (0, 0, 0), 3)
globe = empty('globe', (GX, 0, 3))
obj('ocean', bm, mat('ocean', (0.01, 0.1, 0.45), 0.35)).parent = globe
land, netmat = mat('land', (0.05, 0.3, 0.08), 0.8), mat('net', (0.1, 0.9, 1), 0.3, 8)
dots = []
for i in range(420):
    z = 1 - 2 * (i + 0.5) / 420
    a, q = i * 2.4, math.sqrt(1 - z * z)
    v = Vector((q * math.cos(a), q * math.sin(a), z)) * 3
    if math.sin(v.x * 1.7) + math.sin(v.y * 2.1 + v.z) > 0.25:
        bm = bmesh.new()
        ball(bm, (0, 0, 0), 0.26)
        o = obj('land', bm, land)
        o.location, o.parent = v * 0.96, globe
    if i % 4 == 0:
        bm = bmesh.new()
        ball(bm, (0, 0, 0), 0.06)
        o = obj('dot', bm, netmat)
        o.location, o.parent = v * 1.09, globe
        dots.append(o)

# mysterious figure
bm = bmesh.new()
capsule(bm, (0, 0, 0), (0, 0, 1.9), 0.35, 0.22)
ball(bm, (0, 0, 2.25), 0.34)
ghost = obj('ghost', bm, mat('void', (0.001, 0.001, 0.002), 1))
eyes = [ghost]
for dx in (-0.12, 0.12):
    bm = bmesh.new()
    ball(bm, (0, 0, 0), 0.045)
    e = obj('redeye', bm, mat('red', (1, 0, 0), 0.3, 12))
    e.parent, e.location = ghost, (dx, 0.33, 2.28)
    eyes.append(e)

# Persian final message (message.png is made by render.yml)
me = bpy.data.meshes.new('msg')
me.from_pydata([(-0.048, 0, -0.088), (0.048, 0, -0.088), (0.048, 0, 0.088), (-0.048, 0, 0.088)], [], [(0, 1, 2, 3)])
uv = me.uv_layers.new()
for i, c in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
    uv.data[i].uv = c
mm = mat('msgmat', (0.02, 0.2, 0.25), 0.4, 1.0)
png = os.path.abspath('message.png')
if os.path.exists(png):
    tex = mm.node_tree.nodes.new('ShaderNodeTexImage')
    tex.image = bpy.data.images.load(png)
    b = mm.node_tree.nodes['Principled BSDF']
    for key in ('Base Color', 'Emission Color'):
        mm.node_tree.links.new(tex.outputs['Color'], b.inputs[key])
me.materials.append(mm)
msg = bpy.data.objects.new('msg', me)
sc.collection.objects.link(msg)
msg.parent, msg.location = targets['handR'], (0, 0.018, 0.08)


# ---------- animation ----------
def smooth(k):
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def mix(a, b, k):
    return Vector(a).lerp(Vector(b), smooth(k))


def key(o, path, value, f):
    setattr(o, path, value)
    o.keyframe_insert(path, frame=f)


def show(o, on, f):
    key(o, 'hide_render', not on, f)
    key(o, 'hide_viewport', not on, f)


def cameras(cuts):
    out = []
    for i, (start, lens) in enumerate(cuts):
        d = bpy.data.cameras.new('c%d' % i)
        d.lens, d.clip_start = lens, 0.01
        c = bpy.data.objects.new('c%d' % i, d)
        sc.collection.objects.link(c)
        a = empty('aim%d' % i)
        con = c.constraints.new('TRACK_TO')
        con.target, con.track_axis, con.up_axis = a, 'TRACK_NEGATIVE_Z', 'UP_Y'
        d.dof.use_dof, d.dof.focus_object, d.dof.aperture_fstop = True, a, 2.0
        mk = sc.timeline_markers.new('shot%d' % i, frame=int(start * FPS) + 1)
        mk.camera = c
        out.append((start, c, a))
    sc.camera = out[0][1]
    return out


shots = cameras([(0, 40), (1.7, 70), (3, 35), (5.5, 35), (8, 30), (11.5, 45), (15, 50),
                 (18.5, 70), (22, 55), (26, 35), (30, 40), (33.5, 55), (38, 35), (41, 35)])
head, chest = rig.pose.bones['head'], rig.pose.bones['chest']
head.rotation_mode = chest.rotation_mode = 'XYZ'


def walk(t, start, a, b, dur):
    """Planted-foot walk from a to b. Returns body position, facing, feet (world)."""
    a, b = Vector(a), Vector(b)
    length = (b - a).length
    d = length * max(0.0, min(1.0, (t - start) / dur))
    way = (b - a).normalized()
    side = Vector((way.y, -way.x, 0))
    face = math.atan2(-way.x, way.y)
    stop = smooth((t - start - dur) / 0.4)
    feet = []
    for x, off in ((-0.11, 0.0), (0.11, 0.5)):
        u = d + off
        n, f = math.floor(u), u - math.floor(u)
        sw = min(f / 0.4, 1.0)
        p = a + way * (n + smooth(sw) - 0.3 - off) + side * x
        p.z = 0.08 + (0.11 * math.sin(math.pi * sw) if sw < 1 and d < length else 0)
        q = b + side * x + Vector((0, 0, 0.08))
        feet.append(p.lerp(q, stop))
    return a + way * d, face, feet


def stand(p, face, sit=False):
    m = Matrix.Rotation(face, 3, 'Z')
    y = 0.45 if sit else 0.0
    return [Vector(p) + m @ Vector((x, y, 0.08)) for x in (-0.13, 0.13)]


for f in range(1, END + 1):
    t = (f - 1) / FPS
    P, face, z = Vector((RX, 0, 0)), 0.0, -0.32
    feet = stand(P, 0, True)
    hl, hr = Vector((-0.08, 0.38, 0.95)), Vector((0.08, 0.38, 0.98))
    hx, hy, lean = -0.4, 0.0, -0.05
    if t < 3:
        k = smooth((t - 1.7) / 0.25)
        hx = -0.4 + 0.5 * k
        lean = -0.05 + 0.15 * k
    elif t < 8:
        if t < 5.5:
            P, face, feet = walk(t, 3.0, (RX - 0.3, 0.6, 0), (RX - 2.6, 0.05, 0), 1.6)
            if t > 4.6:
                face = math.pi
        else:
            P, face, feet = walk(t, 5.5, (RX - 0.2, 0.9, 0), (RX + 2.6, 0.15, 0), 1.8)
            if t > 7.3:
                face = math.pi
        z = -0.09
        busy = 1.0 if (4.6 < t < 5.5 or t > 7.3) else 0.0
        swing = math.sin(t * 6.3) * 0.2 * (1 - busy)
        hl = Vector((-0.28, swing + busy * 0.4, 0.9 + busy * 0.15))
        hr = Vector((0.28, -swing + busy * 0.4, 0.9 + busy * (0.2 + 0.08 * math.sin(t * 14))))
        hx = -0.3
    elif t < 15:
        P, face, feet = walk(t, 8.0, (0, -3, 0), (0, 2, 0), 5.0)
        z = -0.08
        hl, hr = Vector((-0.27, math.sin(t * 6.3) * 0.2, 0.9)), Vector((0.12, 0.36, 1.3))
        hy = 0.7 * math.sin(t * 2) if t > 12 else 0
    elif t < 22:
        pass
    elif t < 30:
        P, face, z = Vector((RX + 0.2, 0.9, 0)), math.pi - 0.35, -0.07
        feet = stand(P, face)
        k = smooth((t - 28.4) / 0.4)
        hl = mix((-0.25, 0.05, 0.9), (-0.2, 0.22, 1.55), k)
        hr = mix((0.22, 0.3, 1.2), (0.35, 0.2, 0.95), k)
        hx, lean = 0.05 + 0.15 * k, 0.12 * k
    elif t < 38:
        k = smooth((t - 33.5) / 0.5)
        hx = -0.15 - 0.3 * k
        lean = 0.12 * (1 - k)
    else:
        hl, hr = Vector((-0.06, 0.5, 1.1)), Vector((0.03, 0.5, 1.15))
        k = smooth((t - 41) / 0.4)
        hy = k * 1.0 * math.sin((t - 41) * 3.2)
        hx = -0.45 * (1 - k) + 0.1 * k

    breathe = 0.006 * math.sin(t * 2.4)
    moving = 1 if (3 <= t < 4.6 or 5.5 <= t < 7.3 or 8 <= t < 13) else 0
    jump = math.sin(math.pi * max(0, min((t - 1.75) / 0.35, 1))) + math.sin(math.pi * max(0, min((t - 28.45) / 0.35, 1)))
    step = math.sin(2 * math.pi * t) * moving
    breathe += 0.025 * abs(step) + 0.05 * jump
    face += 0.06 * step
    hx += 0.03 * math.sin(4 * math.pi * t - 0.8) * moving - 0.12 * jump
    m = Matrix.Rotation(face, 3, 'Z')
    key(rig, 'location', (P.x, P.y, z + breathe), f)
    key(rig, 'rotation_euler', (0, 0, face), f)
    for s, foot, hand in (('L', feet[0], hl), ('R', feet[1], hr)):
        key(targets['foot' + s], 'location', foot, f)
        key(targets['hand' + s], 'location', P + m @ hand, f)
        for limb in ('foot', 'hand'):
            key(targets[limb + s], 'rotation_euler', (0, 0, face), f)
    key(head, 'rotation_euler', (hx, hy, 0), f)
    key(chest, 'rotation_euler', (lean, 0, 0), f)

    night = t >= 30
    space = 15 <= t < 22
    for data, path, val in ((sun, 'energy', 0.15 if night else 3.0),
                            (lamp, 'energy', 6 if night else 80),
                            (N['Background'].inputs['Strength'], 'default_value', 0.03 if night or space else 0.8)):
        key(data, path, val, f)
    key(mapping.inputs['Location'], 'default_value', (t * 0.03, 0, 0), f)
    key(sc.view_settings, 'exposure', -10 * smooth((t - 44.2) / 0.5), f)

    for i, (p, base, ang) in enumerate(crowd):
        step = ((t * 0.7 + i) % 4) - 2 if i % 3 == 0 else 0
        key(p, 'location', base + Vector((-math.sin(ang), math.cos(ang), 0)) * step, f)
        key(p, 'rotation_euler', (0, 0, ang + (0 if i % 3 == 0 else 0.3 * math.sin(t * 3 + i))), f)
    key(globe, 'rotation_euler', (0, 0, t * 0.45), f)
    for i, o in enumerate(dots):
        show(o, t < 16 + (i % 23) * 0.22, f)
    for part in reporter:
        show(part, 22 <= t < 30, f)
    show(msg, t >= 38, f)
    for o in eyes:
        show(o, t >= 42, f)
    key(ghost, 'location', mix((RX + 0.9, -1.1, -2.5), (RX + 0.9, -1.1, -0.1), (t - 42) / 1.6), f)

    for i, (start, cam, aim) in enumerate(shots):
        end = shots[i + 1][0] if i + 1 < len(shots) else 45
        if not start <= t < end:
            continue
        k = (t - start) / (end - start)
        V = Vector
        R, G = V((RX, 0, 0)), V((GX, 0, 3))
        phone = P + m @ (hr + V((0, 0.02, 0.08)))
        a, b, look = [
            (R + V((-2, 5, 2)), R + V((-1, 4, 1.7)), R + V((0, 0, 1))),
            (R + V((0.6, 2.6, 1.6)), R + V((0.3, 2.0, 1.5)), R + V((0, 0, 1.3))),
            (R + V((0, 4.8, 2)), R + V((-1.2, 3.6, 1.7)), P + V((0, 0, 1.1))),
            (R + V((-1, 5.2, 2)), R + V((1.2, 4.2, 1.8)), P + V((0, 0, 1.1))),
            (V((-1, 17, 8)), V((0, 11, 2.2)), V((0, 3, 1.2))),
            (P + V((-1.6, 3.4, 1.5)), P + V((0.6, 3.0, 1.6)), P + V((0, 0, 1.3))),
            (G + V((0, 19, 5)), G + V((5, 15, 2)), G),
            (G + V((-6, 17, -1)), G + V((0, 30, 4)), G),
            (R + V((1.9, 3.2, 2.0)), R + V((1.9, 1.3, 2.0)), R + V((1.9, -1.4, 1.95))),
            (R + V((-2.6, 3.6, 1.8)), R + V((-2.0, 3.0, 1.6)), R + V((0.3, 0.6, 1.0))),
            (R + V((2.5, 4.5, 2)), R + V((1.2, 3.2, 1.6)), R + V((0, 0, 1))),
            (R + V((0.8, 2.4, 1.4)), R + V((0.3, 1.6, 1.35)), phone),
            (P + V((0, 0.24, 1.24)), P + V((0, 0.27, 1.23)), phone),
            (R + V((0.3, 4.2, 1.6)), R + V((0.2, 3.4, 1.5)), R + V((0.3, 0, 1.3))),
        ][i]
        shake = 0 if i == 12 else 0.012
        key(cam, 'location', a.lerp(b, smooth(k)) + V((shake * math.sin(t * 7.1), 0, shake * math.sin(t * 5.3))), f)
        key(aim, 'location', look, f)

# phone screen: blue, red (offline), dark at night, lit by the mystery message
bsdf = screen_mat.node_tree.nodes['Principled BSDF']


def colour(material, f, rgb):
    b = material.node_tree.nodes['Principled BSDF']
    for name in ('Base Color', 'Emission Color'):
        key(b.inputs[name], 'default_value', (*rgb, 1), f)


blue, red, black, teal = (0.05, 0.45, 1), (1, 0.03, 0.02), (0.002, 0.002, 0.003), (0.03, 0.6, 0.5)
for sec, c in ((0, blue), (1.7, red), (30, black), (33.5, teal)):
    f = int(sec * FPS) + 1
    if f > 1:
        colour(screen_mat, f - 1, previous)
    colour(screen_mat, f, c)
    previous = c
for material, on in ((led, (0.02, 1, 0.2)), (tvmat, (0.05, 0.2, 0.6)), (pcmat, (0.05, 0.35, 0.8)), (signmat, (0.05, 0.8, 1))):
    off = 330 if material is signmat else 51
    colour(material, 1, on)
    colour(material, off - 1, on)
    colour(material, off, red if material is led else black)
colour(tvmat, 660, black)
colour(tvmat, 661, (0.5, 0.01, 0.02))
colour(tvmat, 900, (0.5, 0.01, 0.02))
colour(tvmat, 901, black)

sc.frame_start, sc.frame_end = 1, END
for engine in ('BLENDER_EEVEE_NEXT', 'BLENDER_EEVEE'):
    try:
        sc.render.engine = engine
        break
    except TypeError:
        pass
sc.render.resolution_x, sc.render.resolution_y, sc.render.fps = 1080, 1920, FPS
for look in ('AgX - Medium High Contrast', 'Medium High Contrast'):
    try:
        sc.view_settings.look = look
        break
    except TypeError:
        pass
sc.frame_set(1)
