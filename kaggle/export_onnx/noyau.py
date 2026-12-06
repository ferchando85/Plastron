"""Noyau Kaggle : exporte en ONNX les encodeurs d'images utilisés pour l'identification visuelle.

- DINOv2 small (facebook/dinov2-small) : vecteur CLS normalisé, 384 dimensions ;
- SigLIP 2 base (google/siglip2-base-patch16-224) : vecteur d'image, 768 dimensions.

Chaque export est vérifié contre PyTorch sur des images aléatoires (écart maximal noté dans le manifeste).
Le serveur Plastron les exécute ensuite avec onnxruntime, sur processeur, sans PyTorch.
"""
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

subprocess.run([sys.executable, "-m", "pip", "install", "-q", "onnx", "onnxruntime", "onnxscript"], check=True)

import numpy as np  # noqa: E402
import onnxruntime as ort  # noqa: E402
import torch  # noqa: E402
from huggingface_hub import model_info  # noqa: E402
from transformers import AutoModel  # noqa: E402

SORTIE = Path("/kaggle/working")
MODELES = {
    "dinov2_small": ("facebook/dinov2-small", 224),
    "siglip2_base": ("google/siglip2-base-patch16-224", 224),
}


class Dinov2(torch.nn.Module):
    def __init__(self, m):
        super().__init__()
        self.m = m

    def forward(self, pixels):
        return self.m(pixel_values=pixels).pooler_output


class Siglip2(torch.nn.Module):
    def __init__(self, m):
        super().__init__()
        self.m = m

    def forward(self, pixels):
        sortie = self.m.get_image_features(pixel_values=pixels)
        # selon la version de transformers : tenseur, ou objet dont pooler_output est le vecteur d'image
        return sortie if isinstance(sortie, torch.Tensor) else sortie.pooler_output


def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


manifeste = {"torch": torch.__version__, "onnxruntime": ort.__version__, "modeles": {}}
for nom, (depot, taille) in MODELES.items():
    t0 = time.time()
    revision = model_info(depot).sha
    base = AutoModel.from_pretrained(depot, revision=revision).eval()
    module = Dinov2(base) if nom.startswith("dinov2") else Siglip2(base)
    x = torch.randn(2, 3, taille, taille)
    chemin = SORTIE / f"{nom}.onnx"
    torch.onnx.export(module, x, str(chemin), input_names=["pixels"], output_names=["vecteur"],
                      dynamic_axes={"pixels": {0: "lot"}, "vecteur": {0: "lot"}}, opset_version=17, dynamo=False)
    with torch.no_grad():
        attendu = module(x).numpy()
    obtenu = ort.InferenceSession(str(chemin), providers=["CPUExecutionProvider"]).run(None, {"pixels": x.numpy()})[0]
    manifeste["modeles"][nom] = {
        "depot": depot, "revision": revision, "taille_entree": taille, "dimension": int(obtenu.shape[1]),
        "ecart_max_onnx_torch": float(np.abs(attendu - obtenu).max()), "sha256": sha256(chemin),
        "octets": chemin.stat().st_size, "duree_s": round(time.time() - t0, 1),
    }
    print(nom, manifeste["modeles"][nom])
(SORTIE / "manifeste_export.json").write_text(json.dumps(manifeste, indent=2))
