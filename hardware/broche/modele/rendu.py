"""Rendus du modèle CONCEPTUEL de la broche avec Blender (sans écran).

  blender -b -P hardware/broche/modele/rendu.py -- --sortie <dossier> [--animation] [--echantillons 64]

Images fixes : vue de trois quarts, face avant, vue éclatée. Animation (--animation) : tour complet de la broche
assemblée, puis éclatement des pièces (PNG numérotés, montés ensuite par ffmpeg). Les STL viennent de broche.py.
"""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ICI = Path(__file__).resolve().parent
STL = ICI / "sortie"
args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
SORTIE = Path(args[args.index("--sortie") + 1]) if "--sortie" in args else ICI / "rendus"
ANIMATION = "--animation" in args
ECHANTILLONS = int(args[args.index("--echantillons") + 1]) if "--echantillons" in args else 64
SORTIE.mkdir(parents=True, exist_ok=True)

# position assemblée (z) et décalage en vue éclatée (z), en mm ; le tissu sépare couvercle et plaque
PIECES = {
    "boitier":          ((0.030, 0.033, 0.040), 0.5, 0.0, 0.0, 56.0),
    "objectif":         ((0.01, 0.01, 0.015), 0.05, 0.0, 0.0, 30.0),
    "camera":           ((0.03, 0.03, 0.035), 0.4, 0.0, 0.0, 30.0),
    "pastille_tactile": ((0.85, 0.45, 0.20), 0.3, 1.0, 0.0, 30.0),
    "cartes":           ((0.04, 0.06, 0.05), 0.45, 0.0, 0.0, 16.0),
    "batterie":         ((0.70, 0.71, 0.73), 0.35, 0.8, 0.0, 4.0),
    "couvercle":        ((0.90, 0.32, 0.04), 0.55, 0.0, 0.0, -6.0),
    "aimants":          ((0.80, 0.80, 0.82), 0.25, 1.0, 0.0, -6.0),
    "plaque":           ((0.90, 0.32, 0.04), 0.55, 0.0, -10.0, -34.0),
    "aimants_plaque":   ((0.80, 0.80, 0.82), 0.25, 1.0, -10.0, -34.0),
}
ASSEMBLE = {n: p[3] for n, p in PIECES.items()}
ECLATE = {n: p[3] + p[4] for n, p in PIECES.items()}

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
for moteur in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        scene.render.engine = moteur
        break
    except TypeError:
        continue
scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
scene.render.fps = 30
if hasattr(scene, "eevee"):
    scene.eevee.taa_render_samples = ECHANTILLONS
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"

monde = bpy.data.worlds.new("monde")
scene.world = monde
monde.use_nodes = True
monde.node_tree.nodes["Background"].inputs[0].default_value = (0.010, 0.012, 0.018, 1)
monde.node_tree.nodes["Background"].inputs[1].default_value = 1.0  # fond sombre


def matiere(nom, couleur, rugosite, metal, emission=None):
    m = bpy.data.materials.new(nom)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*couleur, 1)
    b.inputs["Roughness"].default_value = rugosite
    b.inputs["Metallic"].default_value = metal
    if emission:                                    # shader d'émission seul (DEL allumée)
        arbre = m.node_tree
        em = arbre.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = (*emission, 1)
        em.inputs["Strength"].default_value = 8.0
        arbre.links.new(em.outputs["Emission"], arbre.nodes["Material Output"].inputs["Surface"])
    return m


racine = bpy.data.objects.new("broche", None)
scene.collection.objects.link(racine)
racine.rotation_euler = (math.radians(90), 0, 0)      # face avant (+z du modèle) vers la caméra (-y du monde)
racine.scale = (0.001, 0.001, 0.001)                  # STL en mm, scène en mètres
objets = {}
for nom, (couleur, rug, metal, z0, _) in PIECES.items():
    bpy.ops.wm.stl_import(filepath=str(STL / f"{nom}.stl"))
    o = bpy.context.selected_objects[0]
    o.name = nom
    o.data.materials.append(matiere(nom, couleur, rug, metal))
    o.parent = racine
    o.location.z = z0
    if nom in ("boitier", "couvercle", "plaque"):
        bpy.ops.object.shade_auto_smooth() if hasattr(bpy.ops.object, "shade_auto_smooth") else None
    objets[nom] = o

# DEL d'état allumée (verte) dans son conduit
bpy.ops.mesh.primitive_cylinder_add(radius=1.0, depth=1.2, location=(12.0, 12.5, 22.6))
del_ = bpy.context.object
del_.name = "del"
del_.data.materials.append(matiere("del", (0.2, 1.0, 0.5), 0.2, 0.0, emission=(0.2, 1.0, 0.5)))
del_.parent = racine
objets["del"] = del_
ASSEMBLE |= {"del": 22.6}
ECLATE |= {"del": 22.6 + 56.0}

# caméra et éclairage (unités : mm)
cam_donnees = bpy.data.cameras.new("cam")
cam_donnees.lens = 85
cam_donnees.clip_end = 50
cam_donnees.clip_start = 0.005
cam = bpy.data.objects.new("cam", cam_donnees)
scene.collection.objects.link(cam)
scene.camera = cam
cible = bpy.data.objects.new("cible", None)
scene.collection.objects.link(cible)
cible.location = (0, -0.005, 0)
contrainte = cam.constraints.new("TRACK_TO")
contrainte.target = cible
contrainte.track_axis, contrainte.up_axis = "TRACK_NEGATIVE_Z", "UP_Y"


def lumiere(nom, energie, position, taille, couleur=(1, 1, 1)):
    d = bpy.data.lights.new(nom, "AREA")
    d.energy, d.size, d.color = energie, taille, couleur
    o = bpy.data.objects.new(nom, d)
    o.location = position
    scene.collection.objects.link(o)
    c = o.constraints.new("TRACK_TO")
    c.target = cible
    c.track_axis, c.up_axis = "TRACK_NEGATIVE_Z", "UP_Y"


lumiere("cle", 2.5, (-0.16, -0.22, 0.18), 0.16)
lumiere("remplissage", 1.5, (0.22, -0.16, 0.04), 0.2, (0.85, 0.9, 1.0))
lumiere("contre", 5, (0.06, 0.26, 0.16), 0.12, (0.7, 0.85, 1.0))


def placer_camera(angle_deg, distance=300, hauteur=70):
    a = math.radians(angle_deg)                       # distances en mm, converties en mètres
    cam.location = Vector((math.sin(a) * distance, -math.cos(a) * distance, hauteur)) / 1000


def poser(etat, t=1.0):
    for nom, o in objets.items():
        o.location.z = ASSEMBLE[nom] + (etat[nom] - ASSEMBLE[nom]) * t
    centre = 6.5 + (17.5 - 6.5) * (t if etat is ECLATE else 0.0)   # milieu de l'ensemble (mm, axe avant)
    cible.location = (0, -centre / 1000, 0)


def rendre(chemin):
    scene.render.filepath = str(chemin)
    bpy.ops.render.render(write_still=True)


if not ANIMATION:
    poser(ASSEMBLE)
    placer_camera(-32)
    rendre(SORTIE / "broche_trois_quarts.png")
    placer_camera(0, hauteur=0)
    rendre(SORTIE / "broche_face.png")
    poser(ECLATE)
    placer_camera(-58, distance=440, hauteur=60)
    rendre(SORTIE / "broche_eclatee.png")
else:
    # 0–8 s : un tour complet, assemblée ; 8–11 s : éclatement en continuant à tourner ; 11–14 s : immobile
    n = 14 * 30
    for i in range(n):
        s = i / 30
        if s < 8:
            angle, t = -32 + 360 * s / 8, 0.0
        elif s < 11:
            u = (s - 8) / 3
            angle, t = -32 - 26 * (0.5 - 0.5 * math.cos(math.pi * u)), 0.5 - 0.5 * math.cos(math.pi * u)
        else:
            angle, t = -58, 1.0
        poser(ECLATE, t)
        placer_camera(angle, distance=300 + 140 * t, hauteur=70 - 10 * t)
        rendre(SORTIE / f"img_{i:04d}.png")
