"""(roda no Blender) Refaz o boneco do Tripo para animação realista — tudo automático, a partir do FBX ORIGINAL
riggado no Tripo:
    blender -b -P tools/refazer_boneco.py -- TRIPO_ORIGINAL.fbx SAIDA.fbx PASTA_TESTES

1. Escala real (1,80 m), pés no chão.
2. CORPO em uma malha só, costuras soldadas (ombro, sovaco, cintura, gola).
3. PESOS NOVOS, método robusto (mesmo princípio das ferramentas de auto-rig): uma cópia FECHADA do corpo
   (remesh por voxels: sem buracos nem pedaços soltos) recebe pesos automáticos por "calor" a partir dos ossos;
   os pesos são transferidos para o corpo real pela superfície mais próxima. Pele contínua, sem rasgos entre
   pedaços, sem vazamento da mão para a coxa. Máximo de 4 ossos por vértice.
4. RAQUETE separada: os pedaços da raquete viram UM objeto rígido preso ao osso da mão direita
   (não entorta; o jogo pode trocar ou esconder a raquete).
5. Pose T aplicada como pose de descanso (o Unity monta o avatar humanoide a partir dela).
6. Testes de deformação em poses de tênis + FBX para o Unity.
"""
import bpy, sys, os, math
from mathutils import Vector, Matrix

a = sys.argv[sys.argv.index("--") + 1:]
SRC, OUT_FBX, OUT_DIR = a[0], a[1], a[2]
RACKET_PARTS = {3, 12, 17, 27}
WELD = 0.0015          # m
VOXEL = 0.006          # m: resolução da cópia fechada usada para calcular os pesos
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=SRC)
sc = bpy.context.scene
arm = [o for o in sc.objects if o.type == 'ARMATURE'][0]
meshes = [o for o in sc.objects if o.type == 'MESH']

def part_id(o):
    try: return int(o.name.split("_part_")[1].split(".")[0].split("_")[0])
    except Exception: return -1
def select_only(objs, active):
    if bpy.context.object and bpy.context.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
    for o in sc.objects: o.select_set(False)
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = active

# ---------------------------------------------------------------- 1. real scale, feet on the ground
for m in meshes:
    for md in list(m.modifiers): m.modifiers.remove(md)
    w = m.matrix_world.copy(); m.parent = None; m.matrix_world = w
allv = [m.matrix_world @ v.co for m in meshes for v in m.data.vertices]
S = 1.80 / (max(v.z for v in allv) - min(v.z for v in allv))
dz = -min(v.z for v in allv) * S
for o in [arm] + meshes: o.matrix_world = Matrix.Translation((0, 0, dz)) @ Matrix.Scale(S, 4) @ o.matrix_world
bpy.context.view_layer.update()
select_only([arm] + meshes, arm)
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
print("ESCALA", round(S, 4))

racket = [m for m in meshes if part_id(m) in RACKET_PARTS]
body = [m for m in meshes if m not in racket]
print("PEDACOS corpo", len(body), "raquete", len(racket))

# ---------------------------------------------------------------- 2. body regions (no weld/weight may cross them)
def region(bone):
    b = bone.lower()
    arm_k = ("shoulder", "upperarm", "lowerarm", "hand", "thumb", "index", "middle", "ring", "pinky")
    leg_k = ("upperleg", "lowerleg", "foot", "toes")
    if b.startswith("left_") and any(k in b for k in arm_k): return "LA"
    if b.startswith("right_") and any(k in b for k in arm_k): return "RA"
    if b.startswith("left_") and any(k in b for k in leg_k): return "LL"
    if b.startswith("right_") and any(k in b for k in leg_k): return "RL"
    return "C"
ALLOWED = {"LA": {"LA", "C"}, "RA": {"RA", "C"}, "LL": {"LL", "C"}, "RL": {"RL", "C"}, "C": {"C", "LA", "RA", "LL", "RL"}}
SHOULDER_Z = 1.15        # m: shirt vertices above this may follow the upper arms
for m in body:
    gname = {g.index: g.name for g in m.vertex_groups}; tot = {}
    for v in m.data.vertices:
        for g in v.groups: r = region(gname[g.group]); tot[r] = tot.get(r, 0) + g.weight
    part_reg = max(tot, key=tot.get) if tot else "C"
    # region PER VERTEX (Tripo puts the whole skin in one part): the region of its strongest original weights
    groups = {r: m.vertex_groups.new(name="__R_" + r) for r in ("C", "LA", "RA", "LL", "RL")}
    by = {r: [] for r in groups}
    # only regions that are a real share of this part count (a few shorts vertices following the fingers is a leak)
    total = sum(tot.values()) or 1
    real = {r for r, w in tot.items() if w / total >= 0.10} or {part_reg}
    for v in m.data.vertices:
        t = {}
        for g in v.groups:
            r = region(gname[g.group])
            if r in real: t[r] = t.get(r, 0) + g.weight
        by[max(t, key=t.get) if t else part_reg].append(v.index)
    for r, idx in by.items():
        if idx: groups[r].add(idx, 1.0, 'REPLACE')

# ---------------------------------------------------------------- 3. body: one mesh, seams welded inside each region
select_only(body, body[0]); bpy.ops.object.join()
corpo = bpy.context.view_layer.objects.active; corpo.name = "Corpo"; corpo.data.name = "Corpo"
v0 = len(corpo.data.vertices)
bpy.ops.object.mode_set(mode='EDIT')
for reg in ("C", "LA", "RA", "LL", "RL"):
    gi = corpo.vertex_groups.find("__R_" + reg)
    if gi < 0: continue
    bpy.ops.mesh.select_all(action='DESELECT'); corpo.vertex_groups.active_index = gi
    bpy.ops.object.vertex_group_select(); bpy.ops.mesh.remove_doubles(threshold=WELD)
bpy.ops.object.mode_set(mode='OBJECT')
for p in corpo.data.polygons: p.use_smooth = True
print("SOLDA", v0, "->", len(corpo.data.vertices))
# The AI mesh fuses the arm to the hip where they touched: cut the "bridge" faces that join an arm to anything
# else below the shoulders (they would stretch into a skin sheet as soon as the arm lifts).
import bmesh
rg = {g.index: g.name[4:] for g in corpo.vertex_groups if g.name.startswith("__R_")}
vreg = {}
for v in corpo.data.vertices:
    best = max(((g.weight, rg[g.group]) for g in v.groups if g.group in rg), default=(0, "C"))
    vreg[v.index] = best[1]
bm = bmesh.new(); bm.from_mesh(corpo.data)
bridge = []
for f in bm.faces:
    regs = {vreg[v.index] for v in f.verts}
    arms = regs & {"LA", "RA"}
    if arms and (regs - arms) and min((corpo.matrix_world @ v.co).z for v in f.verts) < SHOULDER_Z:
        bridge.append(f)
    elif len(arms) == 2:
        bridge.append(f)
bmesh.ops.delete(bm, geom=bridge, context='FACES')
loose = [v for v in bm.verts if not v.link_faces]
bmesh.ops.delete(bm, geom=loose, context='VERTS')
bm.to_mesh(corpo.data); bm.free(); corpo.data.update()
print("PONTES cortadas", len(bridge), "faces")

# ---------------------------------------------------------------- 4. weights: Tripo's own, smoothed on a closed proxy
select_only([corpo], corpo)
bpy.ops.object.duplicate(); proxy = bpy.context.view_layer.objects.active; proxy.name = "Proxy"
rm = proxy.modifiers.new("Remesh", 'REMESH'); rm.mode = 'VOXEL'; rm.voxel_size = VOXEL
bpy.ops.object.modifier_apply(modifier=rm.name)
print("PROXY", len(proxy.data.vertices), "vertices")
def transfer(src, dst):
    t = dst.modifiers.new("Transfer", 'DATA_TRANSFER'); t.object = src
    t.use_vert_data = True; t.data_types_verts = {'VGROUP_WEIGHTS'}; t.vert_mapping = 'POLYINTERP_NEAREST'
    t.layers_vgroup_select_src = 'ALL'; t.layers_vgroup_select_dst = 'NAME'
    select_only([dst], dst)
    bpy.ops.object.datalayout_transfer(modifier=t.name)
    bpy.ops.object.modifier_apply(modifier=t.name)
for g in list(proxy.vertex_groups): proxy.vertex_groups.remove(g)
transfer(corpo, proxy)
for g in list(proxy.vertex_groups):
    if g.name.startswith("__R_"): proxy.vertex_groups.remove(g)
select_only([proxy], proxy); bpy.ops.object.mode_set(mode='WEIGHT_PAINT')
bpy.ops.object.vertex_group_smooth(group_select_mode='ALL', factor=0.5, repeat=8, expand=0.0)
bpy.ops.object.mode_set(mode='OBJECT')
for g in list(corpo.vertex_groups):
    if not g.name.startswith("__R_"): corpo.vertex_groups.remove(g)
transfer(proxy, corpo)
bpy.data.objects.remove(proxy, do_unlink=True)
# region filter: a bone from another region never moves this vertex (hand ↛ thigh, thigh ↛ hand)
gname = {g.index: g.name for g in corpo.vertex_groups}
rgi = {g.index: g.name[4:] for g in corpo.vertex_groups if g.name.startswith("__R_")}
removed = 0; fallback = 0
orig_best = {}
for v in corpo.data.vertices:
    vreg = next((rgi[g.group] for g in v.groups if g.group in rgi and g.weight > 0.5), "C")
    keep = []
    for g in v.groups:
        if g.group in rgi: continue
        r = region(gname[g.group]); ok = r in ALLOWED[vreg]
        z = (corpo.matrix_world @ v.co).z; nl = gname[g.group].lower()
        if vreg in ("LA", "RA") and r == "C":
            ok = z > SHOULDER_Z                      # arm skin may follow the chest only at the shoulder
        if vreg in ("LL", "RL") and r == "C":
            ok = "hips" in nl                        # leg skin follows the pelvis, never the spine/arms
        if vreg == "C" and r in ("LA", "RA"):
            ok = any(k in gname[g.group].lower() for k in ("shoulder", "upperarm")) and (corpo.matrix_world @ v.co).z > SHOULDER_Z
        if vreg == "C" and r in ("LL", "RL"):
            ok = "upperleg" in gname[g.group].lower()
        if ok: keep.append((g.group, g.weight))
        else: removed += 1
    s = sum(w for _, w in keep)
    for g in list(v.groups):
        if g.group not in rgi: corpo.vertex_groups[g.group].remove([v.index])
    if s > 1e-6:
        for gi, w in keep: corpo.vertex_groups[gi].add([v.index], w / s, 'REPLACE')
    else: fallback += 1
print("FILTRO regioes: pesos removidos", removed, "vertices sem peso", fallback)
# vertices left with no bone inherit the average weights of their connected neighbours (repeat until none left)
nbr = {v.index: set() for v in corpo.data.vertices}
for e in corpo.data.edges:
    a_, b_ = e.vertices; nbr[a_].add(b_); nbr[b_].add(a_)
def bone_w(i):
    return {g.group: g.weight for g in corpo.data.vertices[i].groups if g.group not in rgi and g.weight > 0}
for it in range(50):
    empty = [v.index for v in corpo.data.vertices if not bone_w(v.index)]
    if not empty: break
    done = 0
    for i in empty:
        acc = {}
        for n in nbr[i]:
            for gi, w in bone_w(n).items(): acc[gi] = acc.get(gi, 0) + w
        s = sum(acc.values())
        if s > 0:
            for gi, w in acc.items(): corpo.vertex_groups[gi].add([i], w / s, 'REPLACE')
            done += 1
    if done == 0: break
print("SEM PESO depois de herdar dos vizinhos:", sum(1 for v in corpo.data.vertices if not bone_w(v.index)))
for g in list(corpo.vertex_groups):
    if g.name.startswith("__R_"): corpo.vertex_groups.remove(g)
select_only([corpo], corpo); bpy.ops.object.mode_set(mode='WEIGHT_PAINT')
bpy.ops.object.vertex_group_limit_total(group_select_mode='ALL', limit=4)
bpy.ops.object.vertex_group_clean(group_select_mode='ALL', limit=0.01, keep_single=True)
bpy.ops.object.vertex_group_normalize_all(group_select_mode='ALL', lock_active=False)
bpy.ops.object.mode_set(mode='OBJECT')
sem = sum(1 for v in corpo.data.vertices if not len(v.groups))
print("TRANSFERENCIA vertices sem peso:", sem)
md = corpo.modifiers.new("Armature", 'ARMATURE'); md.object = arm
w = corpo.matrix_world.copy(); corpo.parent = arm; corpo.matrix_world = w

# ---------------------------------------------------------------- 4. racket: one rigid object on the hand bone
rq = None
if racket:
    select_only(racket, racket[0]); bpy.ops.object.join()
    rq = bpy.context.view_layer.objects.active; rq.name = "Raquete"; rq.data.name = "Raquete"
    for g in list(rq.vertex_groups): rq.vertex_groups.remove(g)
    w = rq.matrix_world.copy()
    rq.parent = arm; rq.parent_type = 'BONE'; rq.parent_bone = "Right_Hand"
    bpy.context.view_layer.update(); rq.matrix_world = w
    print("RAQUETE separada:", len(rq.data.vertices), "vertices, presa em Right_Hand")

# ---------------------------------------------------------------- 5. T-pose as rest pose
select_only([arm], arm); bpy.ops.object.mode_set(mode='POSE')
def reset_pose():
    for pb in arm.pose.bones: pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
def pose_aim(name, d):
    pb = arm.pose.bones[name]; bpy.context.view_layer.update(); mw = arm.matrix_world
    cur = (mw.to_3x3() @ (pb.tail - pb.head)).normalized()
    q = cur.rotation_difference(d.normalized()); head = mw @ pb.head
    M = Matrix.Translation(head) @ q.to_matrix().to_4x4() @ Matrix.Translation(-head)
    new = mw.inverted() @ M @ mw @ pb.matrix
    loc, rot, _ = new.decompose(); pb.matrix = Matrix.LocRotScale(loc, rot, Vector((1, 1, 1))); bpy.context.view_layer.update()
def pose_turn(name, axis, deg):
    """Rotate a bone (and its children) around a WORLD axis through its head."""
    pb = arm.pose.bones[name]; bpy.context.view_layer.update(); mw = arm.matrix_world
    head = mw @ pb.head; q = Matrix.Rotation(math.radians(deg), 4, Vector(axis))
    M = Matrix.Translation(head) @ q @ Matrix.Translation(-head)
    new = mw.inverted() @ M @ mw @ pb.matrix
    loc, rot, _ = new.decompose(); pb.matrix = Matrix.LocRotScale(loc, rot, Vector((1, 1, 1))); bpy.context.view_layer.update()
# character faces -Y; its left is +X
for side, sx in (("Left", 1), ("Right", -1)):
    for b in ("UpperArm", "LowerArm", "Hand"): pose_aim(f"{side}_{b}", Vector((sx, 0, 0)))
rq_w = rq.matrix_world.copy() if rq else None
bpy.ops.object.mode_set(mode='OBJECT')
select_only([corpo], corpo)
bpy.ops.object.modifier_apply(modifier="Armature")
select_only([arm], arm); bpy.ops.object.mode_set(mode='POSE'); bpy.ops.pose.armature_apply(selected=False)
bpy.ops.object.mode_set(mode='OBJECT')
md = corpo.modifiers.new("Armature", 'ARMATURE'); md.object = arm
if rq:
    rq.parent = None; rq.matrix_world = rq_w
    rq.parent = arm; rq.parent_type = 'BONE'; rq.parent_bone = "Right_Hand"
    bpy.context.view_layer.update(); rq.matrix_world = rq_w
print("POSE T aplicada")
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT_DIR, "jogador_v2.blend"))

# ---------------------------------------------------------------- 6. deformation tests (tennis poses) + export
sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.color_type = 'TEXTURE'; sc.display.shading.light = 'STUDIO'
sc.render.resolution_x = 420; sc.render.resolution_y = 520
cam = bpy.data.objects.new("c", bpy.data.cameras.new("c")); sc.collection.objects.link(cam); sc.camera = cam
cam.location = (2.6, -4.2, 1.15); cam.rotation_euler = (math.radians(87), 0, math.radians(32)); cam.data.lens = 45
select_only([arm], arm); bpy.ops.object.mode_set(mode='POSE')
DOWN = lambda sx: Vector((0.25 * sx, 0.05, -1))
tests = {
    "0_tpose": [],
    "1_bracos_baixo": [("aim", "Left_UpperArm", DOWN(1)), ("aim", "Right_UpperArm", DOWN(-1))],
    "2_bracos_cima": [("aim", "Left_UpperArm", Vector((0.3, 0, 1))), ("aim", "Right_UpperArm", Vector((-0.3, 0, 1)))],
    "3_cotovelos": [("aim", "Left_UpperArm", DOWN(1)), ("aim", "Right_UpperArm", DOWN(-1)),
                    ("aim", "Left_LowerArm", Vector((0.1, -1, 0.1))), ("aim", "Right_LowerArm", Vector((-0.1, -1, 0.1)))],
    "4_joelho": [("aim", "Left_UpperArm", DOWN(1)), ("aim", "Right_UpperArm", DOWN(-1)),
                 ("aim", "Right_UpperLeg", Vector((0, -1, -0.15))), ("aim", "Right_LowerLeg", Vector((0, 0, -1)))],
    "5_forehand": [("turn", "Spine", (0, 0, 1), -35), ("aim", "Left_UpperArm", Vector((0.4, -1, 0))),
                   ("aim", "Right_UpperArm", Vector((-1, 0.5, -0.4))), ("aim", "Right_LowerArm", Vector((-0.6, -1, 0))),
                   ("aim", "Left_UpperLeg", Vector((0.15, -0.5, -1))), ("aim", "Left_LowerLeg", Vector((0, 0.3, -1)))],
    "6_saque": [("aim", "Right_UpperArm", Vector((-0.2, 0.2, 1))), ("aim", "Right_LowerArm", Vector((0, 0.7, 0.4))),
                ("aim", "Left_UpperArm", Vector((0.2, -0.3, 1))), ("turn", "Spine", (1, 0, 0), -15)],
}
paths = []
for name, ops in tests.items():
    reset_pose()
    for op in ops:
        if op[0] == "aim": pose_aim(op[1], op[2])
        else: pose_turn(op[1], op[2], op[3])
    p = os.path.join(OUT_DIR, f"v2_teste_{name}.png"); sc.render.filepath = p; bpy.ops.render.render(write_still=True); paths.append(p)
reset_pose(); bpy.ops.object.mode_set(mode='OBJECT')
print("TESTES", ";".join(paths))
objs = [arm, corpo] + ([rq] if rq else [])
select_only(objs, arm)
bpy.ops.export_scene.fbx(filepath=OUT_FBX, use_selection=True, apply_unit_scale=True, apply_scale_options='FBX_SCALE_ALL',
                         add_leaf_bones=False, bake_anim=False, path_mode='STRIP', embed_textures=False,
                         use_armature_deform_only=False, object_types={'ARMATURE', 'MESH'})
print("DONE")
