#!/usr/bin/env python3
"""Tests de scripts/gpu_inventaire.py sur de faux inventaires nvidia-smi (aucun GPU necessaire)."""
import importlib.util
import os
import subprocess
import sys
import tempfile

ICI = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("gpu_inventaire", os.path.join(ICI, "gpu_inventaire.py"))
gi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gi)


def cartes(n, nom, vram, cc, pilote="590.10"):
    return "\n".join(f"{i}, {nom}, {vram}, {cc}, {pilote}" for i in range(n))


CAS = [
    # (titre, csv, moteur attendu, nombre, vram totale attendue en MiB ou None)
    ("cette machine : 1 x RTX 6000D", cartes(1, "NVIDIA RTX 6000D", 85651, "12.0"), "basalt", 1, 85651),
    ("4 x RTX Pro 6000 Blackwell", cartes(4, "NVIDIA RTX PRO 6000 Blackwell Server Edition", 97887, "12.0"), "basalt", 4, 4 * 97887),
    ("DGX Spark (GB10)", cartes(1, "NVIDIA GB10", 122000, "12.1"), "basalt", 1, None),
    ("8 x B200", cartes(8, "NVIDIA B200", 183359, "10.0"), "sglang", 8, 8 * 183359),
    ("8 x H100 SXM", cartes(8, "NVIDIA H100 80GB HBM3", 81559, "9.0"), "sglang", 8, None),
    ("4 x H200 + 4 x B200 (centre de donnees mixte)",
     cartes(4, "NVIDIA H200", 143771, "9.0") + "\n" + "\n".join(f"{i}, NVIDIA B200, 183359, 10.0, 590.10" for i in range(4, 8)),
     "sglang", 8, None),
    ("1 x RTX 4090 (Ada) : SGLang", cartes(1, "NVIDIA GeForce RTX 4090", 24564, "8.9"), "sglang", 1, None),
    ("2 x A100 (Ampere) : SGLang", cartes(2, "NVIDIA A100-SXM4-80GB", 81920, "8.0"), "sglang", 2, None),
    ("RTX Pro 6000 + RTX 4090 : melange -> SGLang", "0, NVIDIA RTX PRO 6000 Blackwell, 97887, 12.0, 590.10\n1, NVIDIA GeForce RTX 4090, 24564, 8.9, 590.10",
     "sglang", 2, None),
    ("Blackwell pro, pilote 575 : SGLang (pilote trop ancien pour Basalt)", cartes(2, "NVIDIA GeForce RTX 5090", 32607, "12.0", "575.51"), "sglang", 2, None),
    ("Turing (T4) : trop ancienne, choix habituel", cartes(1, "Tesla T4", 15360, "7.5"), "actuel", 1, None),
    ("pilote ancien sans compute_cap : architecture lue dans le nom",
     "0, NVIDIA B200, 183359, [N/A], 590.10\n1, NVIDIA B200, 183359, [N/A], 590.10", "sglang", 2, None),
    ("sans compute_cap : RTX 5000 Ada n'est pas une Blackwell", "0, NVIDIA RTX 5000 Ada Generation, 32760, [N/A], 590.10",
     "sglang", 1, None),
    ("sans compute_cap : RTX 5090 est une Blackwell", "0, NVIDIA GeForce RTX 5090, 32607, [N/A], 590.10", "basalt", 1, None),
    ("sortie sans les colonnes compute_cap et pilote (repli de lire_machine)", "0, NVIDIA H100 80GB HBM3, 81559", "sglang", 1, None),
    ("aucune carte", "", "actuel", 0, 0),
]


def main():
    echecs = 0
    for titre, csv, moteur, nombre, vram in CAS:
        inv = gi.inventaire(gi.lire_lignes(csv))
        ok = inv["moteur_recommande"] == moteur and inv["nombre"] == nombre and (vram is None or inv["vram_totale_mib"] == vram)
        print(f"{'OK ' if ok else 'ECHEC'} {titre} -> {inv['moteur_recommande']}, {inv['nombre']} carte(s) ({inv['raison']})")
        echecs += not ok

    # Bout en bout : --csv et --env, comme install.sh l'appellera.
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
        f.write(cartes(8, "NVIDIA B200", 183359, "10.0"))
        chemin = f.name
    try:
        sortie = subprocess.run([sys.executable, os.path.join(ICI, "gpu_inventaire.py"), "--csv", chemin, "--env"],
                                capture_output=True, text=True, check=True).stdout
    finally:
        os.unlink(chemin)
    attendu = {"GPU_COUNT=8", 'GPU_MODELE="NVIDIA B200"', "GPU_FAMILLE=blackwell-dc", "MOTEUR_RECOMMANDE=sglang",
               f"GPU_VRAM_TOTALE_MIB={8 * 183359}", "GPU_VRAM_MIB=183359"}
    manque = attendu - set(sortie.split())
    manque = {m for m in manque if m not in sortie}
    ok = not manque
    print(f"{'OK ' if ok else 'ECHEC'} --csv --env (8 x B200)" + (f" : manque {manque}" if manque else ""))
    echecs += not ok

    print(f"\n{len(CAS) + 1 - echecs}/{len(CAS) + 1} reussis")
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
