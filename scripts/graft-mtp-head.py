#!/usr/bin/env python3
"""Greffe les tenseurs MTP manquants dans un checkpoint Qwen3.8 NVFP4.

Le checkpoint NVIDIA nvidia/Qwen3.8-27B-NVFP4-QAD est incomplet : config.json
declare mtp_num_hidden_layers: 1, mais quatre tenseurs du head MTP sont absents
(mtp.fc.weight, mtp.norm.weight, mtp.pre_fc_norm_embedding.weight,
mtp.pre_fc_norm_hidden.weight). vLLM charge le modele sans avertissement mais laisse
ces poids non initialises : le drafter ne propose jamais un bon jeton, l acceptation
tombe a zero et le decodage speculatif ne rapporte rien.

Constat de la communaute (discussions Hugging Face #2 et #3 du modele) :
- avant : 0 jeton accepte sur 2 646, decode a ~35 tok/s ;
- apres : acceptation 70-85 %, decode a ~67-90 tok/s.

Le correctif applique ici est le meme que le PR #3 du modele : un shard
model-mtp-graft.safetensors contenant les quatre tenseurs, recopies a l identique
depuis Qwen/Qwen3.8-27B, plus une mise a jour de model.safetensors.index.json.

Usage : python3 scripts/graft-mtp-head.py <dossier_modele> [--appliquer]
        (sans --appliquer, se contente de dire ce qui serait fait)
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request

REPO_QAD = 'nvidia/Qwen3.8-27B-NVFP4-QAD'
REPO_QAD_PR = 'refs/pr/3'
GRAFT = 'model-mtp-graft.safetensors'
INDEX = 'model.safetensors.index.json'
SIDECAR = '.mtp-graft.sha256'

MANQUANTS = [
    'mtp.fc.weight',
    'mtp.norm.weight',
    'mtp.pre_fc_norm_embedding.weight',
    'mtp.pre_fc_norm_hidden.weight',
]


def info(msg):
    print('  ' + msg)


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for bloc in iter(lambda: f.read(1024 * 1024), b''):
            h.update(bloc)
    return h.hexdigest()


def url(repo, revision, nom):
    # La revision doit etre encodee : « refs/pr/3 » avec des slashes litteraux
    # renvoie 404 sur Hugging Face, il faut « refs%2Fpr%2F3 ».
    rev = 'main' if revision == 'main' else urllib.parse.quote(revision, safe='')
    return 'https://huggingface.co/%s/resolve/%s/%s' % (repo, rev, nom)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    dossier = sys.argv[1]
    appliquer = '--appliquer' in sys.argv

    chemin_index = os.path.join(dossier, INDEX)
    if not os.path.isfile(chemin_index):
        print('  index introuvable : ' + chemin_index)
        return 1

    with open(chemin_index, encoding='utf-8') as f:
        index = json.load(f)
    wm = index.get('weight_map', {})

    deja = [k for k in MANQUANTS if k in wm]
    if len(deja) == len(MANQUANTS):
        info('les 4 tenseurs MTP sont deja presents : rien a faire')
        return 0
    absents = [k for k in MANQUANTS if k not in wm]
    info('tenseurs MTP absents : ' + ', '.join(absents))

    graft_local = os.path.join(dossier, GRAFT)
    if os.path.isfile(graft_local):
        info('shard de graft deja present : ' + graft_local)
    else:
        # Deux sources possibles : la revision refs/pr/3 du depot, ou la branche main si
        # NVIDIA y a integre le graft entre-temps. On tente les deux dans l ordre :
        # Hugging Face peut nettoyer refs/pr/N une fois le PR fusionne.
        sources = [url(REPO_QAD, REPO_QAD_PR, GRAFT), url(REPO_QAD, 'main', GRAFT)]
        if not appliquer:
            for src in sources:
                info('telechargement possible : ' + src)
            info('mode simulation : relancer avec --appliquer pour ecrire')
            return 0
        tmp = graft_local + '.part'
        # HuggingFace sert les gros fichiers via une redirection xet : urllib ne suit pas
        # cette redirection (HTTP 404 sur le corps), on passe par curl -L.
        telecharge = False
        for src in sources:
            info('telechargement : ' + src)
            if subprocess.call(['curl', '-sL', '--fail', '-m', '1800', '-o', tmp, src]) == 0:
                telecharge = True
                break
            info('  source indisponible, tentative suivante')
        if not telecharge:
            print('  ERREUR : echec du telechargement du graft')
            return 1
        os.replace(tmp, graft_local)
        info('telecharge : %.1f Mo' % (os.path.getsize(graft_local) / 1048576.0))

    if not appliquer:
        return 0

    # l index du PR pointe deja vers le graft : on le telecharge tel quel
    src_index = url(REPO_QAD, REPO_QAD_PR, INDEX)
    info('mise a jour de ' + INDEX + ' depuis la revision ' + REPO_QAD_PR)
    # meme raison que pour le graft : la redirection xet n est pas suivie par urllib.
    idx_tmp = chemin_index + '.pr.tmp'
    rc = subprocess.call(['curl', '-sL', '--fail', '-m', '300', '-o', idx_tmp, src_index])
    if rc != 0:
        print('  ERREUR : echec du telechargement de l index du PR')
        return 1
    with open(idx_tmp, encoding='utf-8') as f:
        nouvel_index = json.load(f)
    os.remove(idx_tmp)

    wm_nouveau = nouvel_index.get('weight_map', {})
    manquants_apres = [k for k in MANQUANTS if k not in wm_nouveau]
    if manquants_apres:
        print('  ERREUR : l index du PR ne contient pas ' + ', '.join(manquants_apres))
        return 1

    # on ne touche qu aux cles mtp : le reste de l index doit rester identique
    for k, v in wm_nouveau.items():
        if k.startswith('mtp.') and k not in wm:
            wm[k] = v
    index['weight_map'] = wm

    if 'metadata' in nouvel_index and 'total_size' in nouvel_index['metadata']:
        index.setdefault('metadata', {})['total_size'] = nouvel_index['metadata']['total_size']

    sauvegarde = chemin_index + '.bak'
    shutil.copy2(chemin_index, sauvegarde)
    with open(chemin_index, 'w', encoding='utf-8') as f:
        json.dump(index, f, indent=2, sort_keys=True)
    info('index mis a jour (sauvegarde : ' + os.path.basename(sauvegarde) + ')')

    # L index modifie n a plus l empreinte du manifeste : sans ce sidecar, le
    # telechargement le retelechargerait a chaque installation, puis le re-grafferait.
    # On note donc son empreinte pour que la verification sache l accepter.
    with open(SIDECAR, 'w', encoding='utf-8') as f:
        f.write(sha256(chemin_index) + '\n')

    # controle : le graft contient bien les quatre tenseurs
    try:
        from safetensors import safe_open
        with safe_open(graft_local, framework='pt') as f:
            cles = set(f.keys())
        for k in MANQUANTS:
            etat = 'OK' if k in cles else 'MANQUANT DANS LE GRAFT'
            info('  graft %s : %s' % (k, etat))
    except ImportError:
        info('safetensors absent : controle des tenseurs non realise')

    return 0


if __name__ == '__main__':
    sys.exit(main())