# -*- coding: utf-8 -*-
"""
dna_polymerase.py
Визуализация работы ДНК-полимеразы в Blender 3.x/4.x (Python API).

Сцена показывает:
1. Двойную спираль ДНК (материнская цепь + комплементарная).
2. Разматывание спирали в точке репликации (аналог действия хеликазы).
3. Движение ДНК-полимеразы вдоль цепи.
4. Присоединение свободных нуклеотидов (A, T, G, C) по принципу
   комплементарности к материнской цепи со стороны вилки репликации.

Запуск:
    blender --background --python dna_polymerase.py
Или через редактор скриптов Blender -> Run Script.
"""

import bpy
import math
import sys

# ----------------------------------------------------------------------------
# НАСТРОЙКИ
# ----------------------------------------------------------------------------
N_BASES = 40              # число пар оснований
HELIX_RADIUS = 2.0        # радиус спирали
RISE = 0.5                # подъём за одну пару оснований (расстояние между парами)
TURN = 36.0               # градусов поворота за пару (10 пар на оборот -> B-ДНК)
BASE_SPHERE = 0.32        # радиус сферы нуклеотида
POLY_RADIUS = 1.6         # радиус "кольца" полимеразы
ANIM_START = 1
ANIM_END = 160            # длительность анимации
REPLICATION_STEP = 0.12   # сколько пар разматывается за 1 кадр на стороне вилки

# Комплементарные пары и цвета (RGB 0-1)
BASE_COLORS = {
    "A": (0.20, 0.60, 0.95),
    "T": (0.95, 0.35, 0.25),
    "G": (0.30, 0.80, 0.35),
    "C": (0.85, 0.75, 0.20),
}
COMPLEMENT = {"A": "T", "T": "A", "G": "C", "C": "G"}

# Демо-последовательность материнской цепи (3' -> 5')
TEMPLATE_SEQ = "".join("ATGCGTACGTTAGCGATCGATCGTACGATCGAT"[i % 33] for i in range(N_BASES))


def clear_scene():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()


def make_material(name, rgb):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.3
    return mat


def helix_position(i, strand):
    """Координаты i-й пары: strand=0 -> цепь 1, strand=1 -> цепь 2 (повёрнута на 180°)."""
    angle = math.radians(i * TURN + (180.0 if strand == 1 else 0.0))
    x = HELIX_RADIUS * math.cos(angle)
    y = HELIX_RADIUS * math.sin(angle)
    z = i * RISE
    return (x, y, z)


def create_sphere(name, loc, radius, mat, segments=16):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=radius, segments=segments,
                                         ring_count=max(8, segments // 2), location=loc)
    obj = bpy.context.object
    obj.name = name
    obj.data.materials.append(mat)
    return obj


def create_cylinder_between(name, p1, p2, radius, mat):
    """Цилиндр между двумя точками (химическая связь / сахар-фосфатный остов)."""
    mid = tuple((a + b) / 2 for a, b in zip(p1, p2))
    vec = tuple(b - a for a, b in zip(p1, p2))
    length = math.sqrt(sum(v * v for v in vec))
    bpy.ops.mesh.primitive_cylinder_add(radius=radius, depth=length, location=mid, vertices=12)
    obj = bpy.context.object
    obj.name = name
    obj.data.materials.append(mat)
    # ориентация цилиндра вдоль вектора
    from mathutils import Vector
    obj.rotation_mode = 'QUATERNION'
    obj.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(Vector(vec))
    return obj


def build_strands_and_bases():
    """Строит две цепи: сферы-нуклеотиды + соединяющие цилиндры-остовы."""
    mats = {b: make_material(f"Base_{b}", c) for b, c in BASE_COLORS.items()}
    backbone_mat = make_material("Backbone", (0.75, 0.75, 0.80))

    strands = [[], []]
    for i in range(N_BASES):
        base = TEMPLATE_SEQ[i]
        for s in (0, 1):
            loc = helix_position(i, s)
            b = base if s == 0 else COMPLEMENT[base]
            obj = create_sphere(f"S{s}_{i}_{b}", loc, BASE_SPHERE, mats[b])
            strands[s].append(obj)

    # сахар-фосфатные остовы (цилиндры между соседними нуклеотидами одной цепи)
    for s in (0, 1):
        for i in range(N_BASES - 1):
            create_cylinder_between(f"BB_s{s}_{i}", helix_position(i, s), helix_position(i + 1, s),
                                    0.09, backbone_mat)

    # водородные связи между парами (визуально — тонкие цилиндры)
    hmat = make_material("HBond", (0.95, 0.95, 1.0))
    for i in range(N_BASES):
        create_cylinder_between(f"H_{i}", helix_position(i, 0), helix_position(i, 1),
                                0.03, hmat)
    return strands


def build_polymerase():
    """Большой полупрозрачный тор вокруг цепи — условная модель полимеразы."""
    mat = bpy.data.materials.new("Polymerase")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.55, 0.35, 0.85, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.25
    bsdf.inputs["Alpha"].default_value = 0.45

    bpy.ops.mesh.primitive_torus_add(major_radius=POLY_RADIUS, minor_radius=0.9,
                                     major_segments=32, minor_segments=12,
                                     location=(0, 0, 0))
    obj = bpy.context.object
    obj.name = "DNA_Polymerase"
    obj.data.materials.append(mat)
    # полупрозрачность требует включённого blend-режима
    obj.active_material.surface_render_method = 'DITHERED'  # Blender 4.x
    try:
        obj.active_material.blend_method = 'BLEND'           # Blender 3.x
    except Exception:
        pass
    return obj


def animate_replication(strands, polymerase):
    """Анимация:
    - полимераза движется вдоль цепи (по оси Z);
    - за ней спираль в точке вилки 'разматывается' — пары перед ней линейны (уже разделены),
      после неё остаются спиральными.
    Упрощение: делаем размыкание водородных связей и слегка разводим цепи в стороны
    в зоне вилки репликации (в анимации через драйверы сложно — используем скрипт-«бэйк»:
    ключи для каждого объекта на каждые 10 кадров)."""
    fork_start = 4
    total = ANIM_END - ANIM_START
    polymerase.location = (0, 0, fork_start * RISE)
    polymerase.keyframe_insert(data_path="location", frame=ANIM_START)

    polymerase.location = (0, 0, (N_BASES - 3) * RISE)
    polymerase.keyframe_insert(data_path="location", frame=ANIM_END)

    # размыкание пар: по мере прохождения вилки нуклеотиды цепи 2 разъезжаются в стороны
    open_width = HELIX_RADIUS * 2.6
    for i in range(N_BASES):
        if i < fork_start:
            continue
        # кадр, в котором вилка доходит до пары i
        f = ANIM_START + int((i - fork_start) / max(N_BASES - fork_start - 1, 1) * total)
        f_open = min(f, ANIM_END)
        obj = strands[1][i]
        start_loc = helix_position(i, 1)
        end_loc = (start_loc[0] + open_width, start_loc[1], start_loc[2])

        obj.location = start_loc
        obj.keyframe_insert(data_path="location", frame=max(f_open - 8, ANIM_START))
        obj.location = end_loc
        obj.keyframe_insert(data_path="location", frame=min(f_open + 8, ANIM_END))

        obj0 = strands[0][i]
        start0 = helix_position(i, 0)
        end0 = (start0[0] - open_width, start0[1], start0[2])
        obj0.location = start0
        obj0.keyframe_insert(data_path="location", frame=max(f_open - 8, ANIM_START))
        obj0.location = end0
        obj0.keyframe_insert(data_path="location", frame=min(f_open + 8, ANIM_END))


def add_free_nucleotides(strands):
    """Свободные нуклеотиды прилетают к вилке репликации (иллюстрация поступления субстратов)."""
    mats = {b: bpy.data.materials[f"Base_{b}"] for b in BASE_COLORS}
    for k in range(6):
        i = 6 + k * 3
        if i >= N_BASES:
            break
        base = COMPLEMENT[TEMPLATE_SEQ[i]]
        target = helix_position(i, 1)
        obj = create_sphere(f"Free_{k}_{base}", (target[0], target[1] - 8, target[2]),
                            BASE_SPHERE * 0.8, mats[base])
        f0 = ANIM_START + k * 15
        obj.keyframe_insert(data_path="location", frame=f0)
        obj.location = (target[0] + 1.0, target[1] - 2.0, target[2])
        obj.keyframe_insert(data_path="location", frame=min(f0 + 15, ANIM_END))
        # после "встройки" объект становится невидимым (скрываем масштабом)
        obj.scale = (1, 1, 1)
        obj.keyframe_insert(data_path="scale", frame=min(f0 + 15, ANIM_END))
        obj.scale = (0.001, 0.001, 0.001)
        obj.keyframe_insert(data_path="scale", frame=min(f0 + 16, ANIM_END))


def setup_camera_light():
    cam_data = bpy.data.cameras.new("Camera")
    cam = bpy.data.objects.new("Camera", cam_data)
    bpy.context.scene.collection.objects.link(cam)
    cam.location = (26, -26, N_BASES * RISE * 0.5)
    cam.rotation_euler = (math.radians(90), 0, math.radians(45))
    bpy.context.scene.camera = cam

    sun_data = bpy.data.lights.new("Sun", type='SUN')
    sun_data.energy = 4.0
    sun = bpy.data.objects.new("Sun", sun_data)
    bpy.context.scene.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(35), math.radians(15), 0)


def main():
    clear_scene()
    strands = build_strands_and_bases()
    poly = build_polymerase()
    animate_replication(strands, poly)
    add_free_nucleotides(strands)
    setup_camera_light()

    scene = bpy.context.scene
    scene.frame_start = ANIM_START
    scene.frame_end = ANIM_END

    # Опциональный рендер кадров:
    # for f in range(ANIM_START, ANIM_END + 1, 20):
    #     scene.frame_set(f)
    #     scene.render.filepath = f"render_dna_{f:04d}.png"
    #     bpy.ops.render.render(write_still=True)

    print("[dna_polymerase] Готово: Space — воспроизведение, вилка движется вдоль спирали.")


if __name__ == "__main__":
    main()
