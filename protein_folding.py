# -*- coding: utf-8 -*-
"""
protein_folding.py
Визуализация фолдинга белка в Blender 3.x/4.x (Python API).

Идея:
1. Читаем последовательность аминокислот из текстового файла (по одной букве на строку
   или одной строкой, напр. "MKTIIALSYIFCLVFA").
2. Строим растянутую (натянутую) цепь из сфер-остатков вдоль прямой/спирали — это
   "развёрнутое" состояние (аналог unfolded state).
3. Считаем целевые координаты каждого остатка для компактного состояния
   (здесь — упрощённая модель: спиральная намотка + случайные компактные смещения,
   детерминированные seed'ом). В реальном проекте сюда можно подставить координаты
   из PDB-файла через библиотеку biopython.
4. Анимируем переход: каждый остаток плавно перемещается из развёрнутого положения
   в целевое с помощью keyframes (LINEAR/BEZIER интерполяция).

Запуск из командной строки:
    blender --background --python protein_folding.py -- sequence.txt

Или: открыть Blender -> Scripting -> открыть файл -> Run Script.
"""

import bpy
import math
import random
import sys
import os

# ----------------------------------------------------------------------------
# НАСТРОЙКИ
# ----------------------------------------------------------------------------
SEQ_FILE = "sequence.txt"      # файл с последовательностью (можно задать через argv)
RADIUS = 0.35                  # радиус сферы-остатка
STEP_UNFOLDED = 1.1            # шаг в развёрнутом состоянии
FOLD_SCALE = 0.28              # коэффициент компактности целевого состояния
SPHERE_SEGMENTS = 16           # сегменты сферы (производительность!)
ANIM_START = 1
ANIM_END = 120                 # длина анимации в кадрах
RANDOM_SEED = 42

# Цвета по классам аминокислот (RGB, 0-1)
AA_GROUPS = {
    "hydrophobic": set("AILMFWVPG"),
    "polar":       set("STNQY"),
    "positive":    set("KRH"),
    "negative":    set("DE"),
    "special":     set("C"),
}
GROUP_COLORS = {
    "hydrophobic": (0.85, 0.65, 0.20),
    "polar":       (0.25, 0.55, 0.95),
    "positive":    (0.10, 0.80, 0.30),
    "negative":    (0.90, 0.25, 0.30),
    "special":     (0.60, 0.40, 0.90),
}
DEFAULT_COLOR = (0.6, 0.6, 0.6)


def read_sequence(path):
    """Считывает последовательность из файла; если файла нет — использует демо."""
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            text = "".join(f.read().split()).upper()
        seq = [c for c in text if c in "ACDEFGHIKLMNPQRSTVWY"]
        if seq:
            return seq
    # демо-последовательность (фрагмент белка)
    return list("MKTIIALSYIFCLVFADYKDDDDK")


def aa_color(aa):
    for group, members in AA_GROUPS.items():
        if aa in members:
            return GROUP_COLORS[group]
    return DEFAULT_COLOR


def unfolded_position(i):
    """Позиция i-го остатка в развёрнутом (вытянутом) состоянии — вдоль оси X."""
    return (i * STEP_UNFOLDED, 0.0, 0.0)


def folded_position(i, n):
    """Упрощённая модель компактного состояния:
    остатки наматываются на спираль (альфа-спираль как первая приближённая форма)."""
    angle = i * 100.0 * math.pi / 180.0          # ~2.8 остатка на оборот
    r = 2.0
    x = i * FOLD_SCALE * 0.9
    y = r * math.cos(angle)
    z = r * math.sin(angle)
    # небольшие детерминированные отклонения (имитация плотной упаковки)
    rnd = random.Random(RANDOM_SEED + i)
    y += rnd.uniform(-0.6, 0.6)
    z += rnd.uniform(-0.6, 0.6)
    return (x, y, z)


def clear_scene():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()


def make_material(name, rgb):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.35
    return mat


def create_residue(aa, index, mat):
    bpy.ops.mesh.primitive_uv_sphere_add(
        radius=RADIUS, segments=SPHERE_SEGMENTS, ring_count=max(8, SPHERE_SEGMENTS // 2),
        location=unfolded_position(index),
    )
    obj = bpy.context.object
    obj.name = f"AA_{index:03d}_{aa}"
    obj.data.materials.append(mat)
    return obj


def animate_fold(obj, index, n, target):
    """Ключи: старт — развёрнуто, финиш — сформированная структура.
    Остатки движутся не одновременно, а волной от N-конца к C-концу."""
    frame0 = ANIM_START + int(index * (ANIM_END - ANIM_START) * 0.3 / max(n - 1, 1))
    frame1 = ANIM_START + int((0.3 + 0.7 * index / max(n - 1, 1)) * (ANIM_END - ANIM_START))

    obj.location = unfolded_position(index)
    obj.keyframe_insert(data_path="location", frame=frame0)

    obj.location = target
    obj.keyframe_insert(data_path="location", frame=max(frame1, frame0 + 5))


def build_backbone(objs):
    """Соединяет остатки 'скелетной' кривой, анимируемой по тем же ключам."""
    curve = bpy.data.curves.new("Backbone", type='CURVE')
    curve.dimensions = '3D'
    curve.bevel_depth = 0.08
    curve.bevel_resolution = 2
    obj = bpy.data.objects.new("Backbone", curve)
    bpy.context.scene.collection.objects.link(obj)

    n = len(objs)
    for i in range(n - 1):
        p0 = objs[i].location
        p1 = objs[i + 1].location
        # сегмент кривой между соседними остатками (в момент вызова — уже сложенная позиция)
        spline = curve.splines.new('POLY')
        spline.points.add(1)
        spline.points[0].co = (*folded_position(i, n), 1.0)
        spline.points[1].co = (*folded_position(i + 1, n), 1.0)
    return obj


def setup_camera_and_light():
    cam_data = bpy.data.cameras.new("Camera")
    cam = bpy.data.objects.new("Camera", cam_data)
    bpy.context.scene.collection.objects.link(cam)
    cam.location = (len(read_sequence(SEQ_FILE)) * 0.14, -18, 4)
    cam.rotation_euler = (math.radians(80), 0, 0)
    bpy.context.scene.camera = cam

    light_data = bpy.data.lights.new("Sun", type='SUN')
    light_data.energy = 3.0
    light = bpy.data.objects.new("Sun", light_data)
    bpy.context.scene.collection.objects.link(light)
    light.rotation_euler = (math.radians(45), math.radians(20), 0)


def main():
    # аргументы командной строки: blender --python protein_folding.py -- seq.txt
    argv = sys.argv
    if "--" in argv:
        extra = argv[argv.index("--") + 1:]
        if extra:
            global SEQ_FILE
            SEQ_FILE = extra[0]

    seq = read_sequence(SEQ_FILE)
    n = len(seq)
    print(f"[protein_folding] Остатков: {n}")

    clear_scene()
    mats = {name: make_material(name, rgb) for name, rgb in GROUP_COLORS.items()}
    mat_default = make_material("AA_default", DEFAULT_COLOR)

    objs = []
    for i, aa in enumerate(seq):
        mat = None
        for group, members in AA_GROUPS.items():
            if aa in members:
                mat = mats[group]
                break
        objs.append(create_residue(aa, i, mat or mat_default))

    for i, obj in enumerate(objs):
        animate_fold(obj, i, n, folded_position(i, n))

    build_backbone(objs)
    setup_camera_and_light()

    scene = bpy.context.scene
    scene.frame_start = ANIM_START
    scene.frame_end = ANIM_END

    # Вывод кадров (опционально раскомментировать):
    # for f in range(ANIM_START, ANIM_END + 1, 20):
    #     scene.frame_set(f)
    #     scene.render.filepath = f"render_fold_{f:04d}.png"
    #     bpy.ops.render.render(write_still=True)

    print("[protein_folding] Готово. Нажмите Space для воспроизведения анимации.")


if __name__ == "__main__":
    main()
