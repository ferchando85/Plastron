"""Montage de la démonstration enregistrée par scripts/demo_video.py (ffmpeg).

Produit, à partir de demo.webm, demo_audio.webm et chronologie.json :
- plastron_demo.mp4 : la séance complète, avec le son, et un bandeau permanent qui dit ce qui est simulé ;
- plastron_demo.gif : extraits accélérés (identification, refus du contournement, guidage) pour le README ;
- plastron_vertical.mp4 : 1080 × 1920, mêmes extraits, à vitesse normale, avec le son (version courte).

  python scripts/monter_demo.py --dossier <dossier de l'enregistrement>
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

BANDEAU = "Voix du technicien et caméra SIMULÉES · serveur et modèles réels"


def bandeau(chemin: Path, largeur: int = 390) -> None:
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGBA", (largeur, 22), (0, 0, 0, 165))
    d = ImageDraw.Draw(img)
    arial = Path("/System/Library/Fonts/Supplemental/Arial.ttf")
    police = ImageFont.truetype(str(arial), 11) if arial.is_file() else ImageFont.load_default(size=11)
    lg = d.textlength(BANDEAU, font=police)
    d.text(((largeur - lg) / 2, 4), BANDEAU, font=police, fill=(255, 255, 255, 255))
    img.save(chemin)


def ff(*args: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True)


def duree(fichier: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(fichier)],
                       capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def extraits(chrono: dict) -> list[tuple[float, float]]:
    tours = chrono["tours"]
    t = {x["technicien"]: x["t"] for x in tours}  # dernière occurrence de chaque phrase
    premier = tours[0]["t"]
    oui = next(x["t"] for x in tours if x["technicien"] == "Oui.")
    contournement = next(x["t"] for x in tours if "saute" in x["technicien"])
    confirmation = next(x["t"] for x in tours if x["technicien"].startswith("C'est fait"))
    fin = t.get("Terminé.", confirmation + 60)
    return [(max(0.0, premier - 6), oui + 14), (contournement - 5, contournement + 9),
            (confirmation - 6, min(confirmation + 32, fin + 4))]


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--dossier", type=Path, required=True)
    d = a.parse_args().dossier
    chrono = json.loads((d / "chronologie.json").read_text())
    decalage = chrono["decalage_son_s"]
    bandeau(d / "bandeau.png")
    # 1. Séance complète avec le son (le son commence `decalage` s après l'image).
    ff("-i", str(d / "demo.webm"), "-itsoffset", f"{decalage}", "-i", str(d / "demo_audio.webm"),
       "-i", str(d / "bandeau.png"), "-filter_complex", "[0:v]fps=15[v];[v][2:v]overlay=0:H-h[o]",
       "-map", "[o]", "-map", "1:a", "-c:v", "libx264", "-crf", "30", "-preset", "slow",
       "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", str(d / "plastron_demo.mp4"))
    # 2. Extraits : découpe de la séance complète (image et son déjà alignés).
    morceaux = []
    for i, (debut, fin) in enumerate(extraits(chrono)):
        m = d / f"extrait_{i}.mp4"
        ff("-ss", f"{debut}", "-to", f"{fin}", "-i", str(d / "plastron_demo.mp4"), "-c:v", "libx264", "-crf", "22",
           "-c:a", "aac", str(m))
        morceaux.append(m)
    liste = d / "extraits.txt"
    liste.write_text("".join(f"file '{m.name}'\n" for m in morceaux))
    ff("-f", "concat", "-safe", "0", "-i", str(liste), "-c", "copy", str(d / "extraits.mp4"))
    # 3. GIF accéléré (×1,6), 8 images/s, 300 px de large.
    ff("-i", str(d / "extraits.mp4"), "-vf",
       "setpts=PTS/1.6,fps=8,scale=300:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=64[p];[b][p]paletteuse",
       str(d / "plastron_demo.gif"))
    # 4. Version verticale 1080 × 1920 avec le son.
    ff("-i", str(d / "extraits.mp4"), "-vf", "scale=-2:1920:flags=lanczos,pad=1080:1920:(ow-iw)/2:0:color=0x1d2a33",
       "-c:v", "libx264", "-crf", "24", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart",
       str(d / "plastron_vertical.mp4"))
    for f in ("plastron_demo.mp4", "plastron_demo.gif", "plastron_vertical.mp4"):
        print(f, f"{(d / f).stat().st_size / 1e6:.1f} Mo", f"{duree(d / f):.1f} s" if f.endswith("mp4") else "")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
