#!/usr/bin/env python3
"""Test de la repartition VRAM entre vLLM et ComfyUI.

- les deux parts font toujours 1,0 (une part de 0,975 pour vLLM laisse 0,025 a ComfyUI)
- un reglage manuel de VLLM_GPU_MEMORY_UTIL dans le .env est respecte s il est compatible,
  et refuse avec un avertissement s il est trop petit pour le modele

Usage : python3 scripts/test-vllm-vram.py
"""

import importlib.util
import os
import sys

ICI = os.path.dirname(os.path.abspath(__file__))


def charger():
    spec = importlib.util.spec_from_file_location(
        "dvm", os.path.join(ICI, "download-vllm-model.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    mod = charger()
    cas = [
        ("aucun reglage manuel", 0.6, None, (0.6, 0.4, False)),
        ("manuel = valeur calculee", 0.6, 0.6, (0.6, 0.4, False)),
        ("manuel plus grand", 0.6, 0.7, (0.7, 0.3, False)),
        ("manuel trop petit", 0.6, 0.4, (0.6, 0.4, True)),
        ("sans ComfyUI, 0,975", 0.975, None, (0.975, 0.025, False)),
        ("manuel = 1.0", 0.975, 1.0, (1.0, 0.0, False)),
    ]
    echecs = 0
    for nom, part, manuel, attendu in cas:
        util, comfyui, avert = mod.decider_util(part, manuel)
        obtenu = (round(util, 3), round(comfyui, 3), bool(avert))
        if obtenu != attendu:
            print("ECHEC %s : %s obtenu, %s attendu" % (nom, obtenu, attendu))
            echecs += 1
            continue
        if abs(util + comfyui - 1.0) > 1e-9:
            print("ECHEC %s : les deux parts font %.3f, pas 1.0" % (nom, util + comfyui))
            echecs += 1
            continue
        print("OK  %-26s vLLM %.3f / ComfyUI %.3f%s"
              % (nom, util, comfyui, " (avertissement)" if avert else ""))
    if echecs:
        print("%d verification(s) en echec" % echecs)
        return 1
    print("Repartition VRAM vLLM / ComfyUI : OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
