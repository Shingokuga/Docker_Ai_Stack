// Stack universelle \u2014 boutons d'outils sous la zone de saisie d'Open WebUI.
//
// Open WebUI charge /static/loader.js sur chaque page (fichier vide d'origine, prevu pour du JavaScript
// personnalise). Celui-ci est monte par docker-compose.yml a la SOURCE (/app/build/static/loader.js) :
// au demarrage, Open WebUI vide son dossier static et le recopie depuis la source.
// Modifier ce fichier SUR PLACE (editeur, pas sed -i ni mv) : le montage d'un fichier suit son inode. Test :
// ./stack test-interface (Chromium sans ecran).
//
// Boutons, juste apres le \u00ab + \u00bb : Image (format libre, carre, paysage, portrait), Modifier l'image,
// Document (Word / PDF / Excel / PowerPoint), Recherche web, Interpreteur de code, Son (musique, effet).
// Raccourcis : Alt+Maj+lettre (I, M, D, W, C, S), indiques au survol. Entrees des outils en JSON : rendu lisible. Erreurs en francais clair. Un bouton allume IMPOSE son outil pour le message envoye, puis
// s'eteint. Mecanisme : a l'envoi (POST /api/chat/completions), l'identifiant du filtre activable du
// bouton (openwebui-tools/bouton_outil.py, installe sous bouton_image, bouton_word...) est ajoute a
// \u00ab filter_ids \u00bb ; c'est le serveur qui ajoute l'outil et donne la consigne au modele. Un bouton n'est
// montre que si son filtre existe pour le modele choisi (service actif). Sans ce script, les memes
// filtres restent dans \u00ab + \u00bb > Integrations.
//
// JavaScript simple (pas de syntaxe recente) pour les anciens navigateurs. Version : 1.5.0
(function () {
	'use strict';
	if (window.__ustackBoutons) return;
	window.__ustackBoutons = true;

	function svg(d) {
		return '<svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="1.6" ' +
			'stroke="currentColor" class="ustack-ico" aria-hidden="true"><path stroke-linecap="round" ' +
			'stroke-linejoin="round" d="' + d + '"/></svg>';
	}
	var ICONES = {
		image: 'm2.25 15.75 5.159-5.159a2.25 2.25 0 0 1 3.182 0l5.159 5.159m-1.5-1.5 1.409-1.409a2.25 2.25 0 0 1 3.182 0l2.909 2.909M3.75 21h16.5A1.5 1.5 0 0 0 21.75 19.5V4.5A1.5 1.5 0 0 0 20.25 3H3.75A1.5 1.5 0 0 0 2.25 4.5v15A1.5 1.5 0 0 0 3.75 21Zm9-13.5h.008v.008H12.75V7.5Z',
		modifier: 'm16.862 4.487 1.687-1.688a1.875 1.875 0 1 1 2.652 2.652L10.582 16.07a4.5 4.5 0 0 1-1.897 1.13L6 18l.8-2.685a4.5 4.5 0 0 1 1.13-1.897l8.932-8.931Zm0 0L19.5 7.125',
		document: 'M19.5 14.25v-2.625a3.375 3.375 0 0 0-3.375-3.375h-1.5A1.125 1.125 0 0 1 13.5 7.125v-1.5a3.375 3.375 0 0 0-3.375-3.375H8.25m2.25 0H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 0 0-9-9Z',
		web: 'M12 21a9.004 9.004 0 0 0 8.716-6.747M12 21a9.004 9.004 0 0 1-8.716-6.747M12 21c2.485 0 4.5-4.03 4.5-9S14.485 3 12 3m0 18c-2.485 0-4.5-4.03-4.5-9S9.515 3 12 3m0 0a8.997 8.997 0 0 1 7.843 4.582M12 3a8.997 8.997 0 0 0-7.843 4.582m15.686 0A11.953 11.953 0 0 1 12 10.5c-2.998 0-5.74-1.1-7.843-2.918m15.686 0A8.959 8.959 0 0 1 21 12c0 .778-.099 1.533-.284 2.253m0 0A17.919 17.919 0 0 1 12 16.5c-3.162 0-6.133-.815-8.716-2.247m0 0A9.015 9.015 0 0 1 3 12c0-1.605.42-3.113 1.157-4.418',
		code: 'M17.25 6.75 22.5 12l-5.25 5.25m-10.5 0L1.5 12l5.25-5.25m7.5-3-4.5 16.5',
		son: 'm9 9 10.5-3m0 6.553v3.75a2.25 2.25 0 0 1-1.632 2.163l-1.32.377a1.803 1.803 0 1 1-.99-3.467l2.31-.66a2.25 2.25 0 0 0 1.632-2.163Zm0 0V2.25L9 5.25v10.303m0 0v3.75a2.25 2.25 0 0 1-1.632 2.163l-1.32.377a1.803 1.803 0 0 1-.99-3.467l2.31-.66A2.25 2.25 0 0 0 9 15.553Z'
	};

	// cle : identifiant du bouton ; filtres : identifiants des filtres (un seul, sauf Document : un par format)
	// formats : [valeur, entree du menu, libelle du bouton allume] ; touche : raccourci Alt+Maj+touche (e.code)
	var BOUTONS = [
		{ cle: 'image', nom: 'Image', icone: 'image', touche: 'KeyI', aide: 'Cr\u00e9er une image \u00e0 partir du message',
			filtres: { libre: 'bouton_image', carre: 'bouton_image_carre', paysage: 'bouton_image_paysage', portrait: 'bouton_image_portrait' },
			formats: [['libre', 'Format libre', 'Image'], ['carre', 'Carr\u00e9 (1:1)', 'Image 1:1'],
				['paysage', 'Paysage (16:9)', 'Image 16:9'], ['portrait', 'Portrait (9:16)', 'Image 9:16']] },
		{ cle: 'modifier', nom: "Modifier l'image", icone: 'modifier', touche: 'KeyM', filtres: { '': 'bouton_modifier_image' }, aide: 'Modifier la derni\u00e8re image de la conversation selon le message' },
		{ cle: 'document', nom: 'Document', icone: 'document', touche: 'KeyD', aide: 'Produire la r\u00e9ponse dans un fichier',
			filtres: { word: 'bouton_word', pdf: 'bouton_pdf', excel: 'bouton_excel', powerpoint: 'bouton_powerpoint' },
			formats: [['word', 'Word'], ['pdf', 'PDF'], ['excel', 'Excel'], ['powerpoint', 'PowerPoint']] },
		{ cle: 'web', nom: 'Recherche web', icone: 'web', touche: 'KeyW', filtres: { '': 'bouton_recherche_web' }, aide: 'Chercher sur internet avant de r\u00e9pondre' },
		{ cle: 'code', nom: 'Code', icone: 'code', touche: 'KeyC', filtres: { '': 'bouton_code' }, aide: "Utiliser l'interpr\u00e9teur de code (Python)" },
		{ cle: 'son', nom: 'Son', icone: 'son', touche: 'KeyS', aide: 'Cr\u00e9er une musique ou un effet sonore \u00e0 partir du message',
			filtres: { musique: 'bouton_musique', effet: 'bouton_effet' },
			formats: [['musique', 'Musique'], ['effet', 'Effet sonore']] }
	];
	var LETTRE = { KeyI: 'I', KeyM: 'M', KeyD: 'D', KeyW: 'W', KeyC: 'C', KeyS: 'S' };
	var etat = {};          // cle -> '' (allume) ou format (Document) ; absent = eteint
	var filtresModeles = {}; // id du modele -> { id du filtre: true } ; vide tant que /api/models n'a pas repondu
	var modelesCharges = false;

	// ------------------------------------------------------------ style
	var style = document.createElement('style');
	style.textContent =
		'#ustack-boutons{display:flex;gap:6px;align-items:center;flex-shrink:0;margin-left:4px}' +
		'.ustack-btn{display:inline-flex;align-items:center;gap:4px;height:28px;padding:0 10px;border-radius:9999px;' +
		'border:1px solid rgba(120,120,120,.28);background:transparent;font-size:12.5px;line-height:1;cursor:pointer;' +
		'color:inherit;opacity:.8;white-space:nowrap;transition:background .12s,opacity .12s,border-color .12s}' +
		'.ustack-btn:hover{opacity:1;background:rgba(120,120,120,.10)}' +
		'.ustack-btn.ustack-on{opacity:1;background:#2563eb;border-color:#2563eb;color:#fff}' +
		'.ustack-ico{width:15px;height:15px;flex-shrink:0}' +
		'#ustack-menu{position:fixed;z-index:9999;min-width:150px;padding:4px;border-radius:12px;background:#fff;color:#111;' +
		'border:1px solid rgba(120,120,120,.25);box-shadow:0 8px 24px rgba(0,0,0,.15);font-size:13px}' +
		'.dark #ustack-menu{background:#1f1f1f;color:#eee}' +
		'#ustack-menu button{display:block;width:100%;text-align:left;padding:7px 10px;border-radius:8px;background:none;border:0;color:inherit;cursor:pointer}' +
		'#ustack-menu button:hover{background:rgba(120,120,120,.14)}' +
		'@media (max-width:640px){.ustack-btn .ustack-txt{display:none}.ustack-btn{padding:0 7px}}' +
		'#ustack-boutons.ustack-compact .ustack-btn:not(.ustack-on) .ustack-txt{display:none}' +
		'#ustack-boutons.ustack-compact .ustack-btn:not(.ustack-on){padding:0 7px}' +
		'#ustack-boutons.ustack-compact .ustack-btn:not(.ustack-on) .ustack-txt{display:none}' +
		'#ustack-boutons.ustack-compact .ustack-btn:not(.ustack-on){padding:0 7px}' +
		'.ustack-json{flex:1;min-width:0;display:flex;flex-direction:column;gap:6px}' +
		'.ustack-json-pre{margin:0;white-space:pre-wrap;word-break:break-word;max-height:420px;overflow:auto;font-size:11.5px}' +
		'.ustack-carte{border:1px solid rgba(120,120,120,.25);border-radius:10px;padding:6px 10px}' +
		'.ustack-carte>summary{cursor:pointer;font-weight:600;font-size:12px}' +
		'.ustack-carte-texte{white-space:pre-wrap;word-break:break-word;margin-top:6px;max-height:420px;overflow:auto;font-size:11.5px;line-height:1.45}' +
		'.ustack-carte-meta{font-size:11px;opacity:.7;margin-top:4px}' +
		'#ustack-aide{position:fixed;right:14px;bottom:14px;z-index:40;font:13px/1.35 system-ui,sans-serif}' +
		'#ustack-aide-btn{width:34px;height:34px;border-radius:50%;border:1px solid rgba(128,128,128,.35);background:rgba(255,255,255,.92);color:#333;cursor:pointer;font-size:16px;font-weight:600;box-shadow:0 1px 4px rgba(0,0,0,.15)}' +
		'.dark #ustack-aide-btn{background:rgba(40,40,40,.95);color:#eee}' +
		'#ustack-aide-menu{position:absolute;right:0;bottom:42px;min-width:210px;padding:6px;border-radius:12px;border:1px solid rgba(128,128,128,.3);background:#fff;color:#222;box-shadow:0 4px 18px rgba(0,0,0,.2)}' +
		'.dark #ustack-aide-menu{background:#262626;color:#eee}' +
		'#ustack-aide-menu a{display:block;padding:6px 10px;border-radius:8px;color:inherit;text-decoration:none}' +
		'#ustack-aide-menu a:hover{background:rgba(128,128,128,.18)}' +
		'#ustack-aide-menu .ustack-aide-titre{padding:6px 10px 2px;font-size:11px;opacity:.6;text-transform:uppercase;letter-spacing:.04em}' +
		'@media (max-width:768px){#ustack-aide{display:none}}' +
		'.ustack-erreur{display:flex;flex-direction:column;gap:4px;font-size:13.5px;line-height:1.45;color:inherit}' +
		'.ustack-erreur-titre{font-weight:600}' +
		'.ustack-erreur details{font-size:11.5px;opacity:.75}.ustack-erreur summary{cursor:pointer}' +
		'.ustack-erreur pre{white-space:pre-wrap;word-break:break-word;margin:4px 0 0;font-size:11px}' +
		'.ustack-brut{white-space:nowrap;align-self:flex-start;font-size:10.5px;opacity:.6;background:none;border:0;padding:0;cursor:pointer;color:inherit;text-decoration:underline}';
	document.head.appendChild(style);

	// ------------------------------------------------------------ modele choisi et filtres disponibles
	function jeton() {
		try { return localStorage.getItem('token') || ''; } catch (e) { return ''; }
	}
	function modeleChoisi() {
		try {
			var ids = JSON.parse(sessionStorage.getItem('selectedModels') || '[]').filter(function (m) { return m; });
			if (ids.length) return ids[0];
		} catch (e) { /* rien */ }
		return null;
	}
	function chargerModeles() {
		if (!jeton()) return;
		fetchOrigine.call(window, '/api/models', { headers: { Authorization: 'Bearer ' + jeton() } })
			.then(function (r) { return r.ok ? r.json() : null; })
			.then(function (rep) {
				var liste = rep && (rep.data || rep);
				if (!liste || !liste.length) return;
				filtresModeles = {};
				liste.forEach(function (m) {
					var f = {};
					(m.filters || []).forEach(function (x) { if (x && x.id) f[x.id] = true; });
					filtresModeles[m.id] = f;
				});
				modelesCharges = true;
				peindreTout();
			})
			.catch(function () { /* le serveur repondra au prochain essai */ });
	}
	// Filtres du modele choisi. Dans un nouvel onglet, Open WebUI n'ecrit selectedModels qu'au premier changement
	// de modele : modele inconnu = filtres presents sur au moins un modele (les filtres des boutons sont globaux).
	function filtresChoisis() {
		var m = modeleChoisi();
		if (m && filtresModeles[m]) return filtresModeles[m];
		var tous = {};
		for (var k in filtresModeles) for (var f in filtresModeles[k]) tous[f] = true;
		return tous;
	}
	// un bouton est montre si au moins un de ses filtres existe pour le modele choisi
	var rechargePrevue = false;
	function disponible(b) {
		if (!modelesCharges) return true;
		var f = filtresChoisis();
		// liste des modeles sans aucun filtre (serveur qui recharge ses fonctions) : on montre tout et on redemande
		if (!Object.keys(f).length) {
			if (!rechargePrevue) { rechargePrevue = true; setTimeout(function () { rechargePrevue = false; chargerModeles(); }, 5000); }
			return true;
		}
		for (var k in b.filtres) { if (f[b.filtres[k]]) return true; }
		return false;
	}
	function formatsDisponibles(b) {
		var f = filtresChoisis();
		return b.formats.filter(function (x) { return !modelesCharges || f[b.filtres[x[0]]]; });
	}

	// ------------------------------------------------------------ boutons
	function libelle(b) {
		if (b.formats && etat[b.cle]) {
			for (var i = 0; i < b.formats.length; i++) if (b.formats[i][0] === etat[b.cle]) return b.formats[i][2] || b.formats[i][1];
		}
		return b.nom;
	}
	function peindre(b, el) {
		var allume = Object.prototype.hasOwnProperty.call(etat, b.cle);
		el.className = 'ustack-btn' + (allume ? ' ustack-on' : '');
		el.setAttribute('aria-pressed', allume ? 'true' : 'false');
		el.innerHTML = svg(ICONES[b.icone]) + '<span class="ustack-txt">' + libelle(b) + (b.formats && !allume ? ' \u25be' : '') + '</span>';
		el.style.display = disponible(b) ? '' : 'none';
	}
	function peindreTout() {
		BOUTONS.forEach(function (b) {
			var el = document.querySelector('[data-ustack="' + b.cle + '"]');
			if (el) peindre(b, el);
		});
		compacter();
	}
	// Si la rangee deborde (fenetre etroite, modele au nom long), les boutons eteints passent en icone seule
	// (nom au survol) ; les boutons allumes gardent leur libelle.
	function compacter() {
		var rangee = document.getElementById('ustack-boutons');
		if (!rangee || !rangee.parentNode) return;
		var zone = rangee.parentNode;
		rangee.classList.remove('ustack-compact');
		if (zone.scrollWidth > zone.clientWidth + 1) rangee.classList.add('ustack-compact');
	}
	window.addEventListener('resize', function () { setTimeout(compacter, 50); });
	function fermerMenu() {
		var m = document.getElementById('ustack-menu');
		if (m) m.parentNode.removeChild(m);
	}
	function ouvrirFormats(b, el) {
		fermerMenu();
		var menu = document.createElement('div');
		menu.id = 'ustack-menu';
		menu.setAttribute('role', 'menu');
		formatsDisponibles(b).forEach(function (x) {
			var item = document.createElement('button');
			item.type = 'button';
			item.setAttribute('role', 'menuitem');
			item.textContent = x[1];
			item.addEventListener('click', function (e) {
				e.preventDefault(); e.stopPropagation();
				etat[b.cle] = x[0];
				fermerMenu();
				peindre(b, el);
				var saisie = document.getElementById('chat-input');
				if (saisie) saisie.focus();
			});
			menu.appendChild(item);
		});
		document.body.appendChild(menu);
		var r = el.getBoundingClientRect();
		var haut = r.top - menu.offsetHeight - 6;
		menu.style.left = Math.max(8, r.left) + 'px';
		menu.style.top = (haut > 8 ? haut : r.bottom + 6) + 'px';
	}
	function creer(b) {
		var el = document.createElement('button');
		el.type = 'button';
		el.setAttribute('data-ustack', b.cle);
		el.title = b.aide + (b.touche ? ' (Alt+Maj+' + LETTRE[b.touche] + ')' : '');
		el.addEventListener('click', function (e) {
			e.preventDefault(); e.stopPropagation();
			if (Object.prototype.hasOwnProperty.call(etat, b.cle)) {
				delete etat[b.cle];
				fermerMenu();
			} else if (b.formats) {
				ouvrirFormats(b, el);
				return;
			} else {
				etat[b.cle] = '';
			}
			peindre(b, el);
		});
		peindre(b, el);
		return el;
	}
	// Raccourcis : Alt+Maj+lettre. Un bouton a formats ouvre son menu ; fleches et Entree pour choisir, Echap ferme.
	document.addEventListener('keydown', function (e) {
		var menu = document.getElementById('ustack-menu');
		if (menu && (e.key === 'Escape' || e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
			e.preventDefault();
			if (e.key === 'Escape') { fermerMenu(); return; }
			var items = [].slice.call(menu.querySelectorAll('button'));
			var i = items.indexOf(document.activeElement);
			i = e.key === 'ArrowDown' ? (i + 1) % items.length : (i <= 0 ? items.length - 1 : i - 1);
			if (items[i]) items[i].focus();
			return;
		}
		if (!e.altKey || !e.shiftKey || e.ctrlKey || e.metaKey) return;
		var b = BOUTONS.filter(function (x) { return x.touche === e.code; })[0];
		var el = b && document.querySelector('[data-ustack="' + b.cle + '"]');
		if (!el || el.style.display === 'none') return;
		e.preventDefault(); e.stopPropagation();
		el.click();
		var m = document.getElementById('ustack-menu');
		var premier = m && m.querySelector('button');
		if (premier) premier.focus();
	}, true);
	document.addEventListener('click', function (e) {
		var m = document.getElementById('ustack-menu');
		if (m && !m.contains(e.target)) fermerMenu();
	}, true);

	// Les boutons vont dans la zone des pastilles d'Open WebUI, juste apres le bloc du \u00ab + \u00bb. Si la structure
	// change (mise a jour), repli : juste apres le bloc du \u00ab + \u00bb, sans rien casser.
	function installer() {
		var plus = document.getElementById('input-menu-button');
		if (!plus) return;
		var bloc = plus.closest('div.self-end') || plus.parentNode;
		if (!bloc || !bloc.parentNode) return;
		var existant = document.getElementById('ustack-boutons');
		if (existant && bloc.parentNode.contains(existant)) return;
		if (existant) existant.parentNode.removeChild(existant);
		var rangee = document.createElement('div');
		rangee.id = 'ustack-boutons';
		BOUTONS.forEach(function (b) { rangee.appendChild(creer(b)); });
		var zone = bloc.nextElementSibling;
		if (zone && /overflow-x-auto/.test(zone.className)) {
			zone.insertBefore(rangee, zone.firstChild);
		} else {
			bloc.parentNode.insertBefore(rangee, bloc.nextSibling);
		}
	}
	var prevu = false;
	new MutationObserver(function () {
		if (prevu) return;
		prevu = true;
		setTimeout(function () { prevu = false; installer(); peindreTout(); try { rendreEntrees(); } catch (e) { /* rien */ } try { chargerRole(); rendreErreurs(false); } catch (e) { /* rien */ } try { menuAide(); } catch (e) { /* rien */ } }, 120);
	}).observe(document.documentElement, { childList: true, subtree: true });

	// Changement de modele : sessionStorage.selectedModels change sans evenement : on surveille.
	var dernierModele = null;
	setInterval(function () {
		var m = modeleChoisi();
		if (m !== dernierModele) {
			dernierModele = m;
			if (!modelesCharges) chargerModeles();
			peindreTout();
		}
	}, 800);

	// ------------------------------------------------------------ entrees des outils lisibles
	// Dans le detail d'un appel d'outil ([id$="-tool-call"]), Open WebUI affiche chaque argument sur une ligne :
	// <span>cle</span> <span>valeur</span>. Une valeur JSON (liste ou objet, par exemple \u00ab tasks \u00bb de
	// run_parallel_sub_agents) arrive sur une seule ligne avec ses \n et \" : on cache la valeur d'origine (jamais
	// modifiee, Svelte la garde) et on ajoute a cote un rendu lisible ; \u00ab brut \u00bb rebascule sur l'original.
	var CHAMPS_TITRE = ['description', 'titre', 'title', 'nom', 'name', 'agent', 'id'];
	var CHAMPS_TEXTE = ['prompt', 'consigne', 'instructions', 'message', 'contenu', 'content', 'texte', 'text', 'result', 'resultat', 'error', 'erreur'];
	function premierChamp(o, liste) {
		for (var i = 0; i < liste.length; i++) if (typeof o[liste[i]] === 'string' && o[liste[i]]) return liste[i];
		return null;
	}
	function enCartes(v) {
		return Array.isArray(v) && v.length > 0 && v.every(function (x) {
			return x && typeof x === 'object' && !Array.isArray(x) && premierChamp(x, CHAMPS_TEXTE);
		});
	}
	// objet dont un champ est une liste de taches ou de resultats (sortie de run_parallel_sub_agents) : ce champ
	function listeDeCartes(v) {
		if (enCartes(v)) return { liste: v, reste: {} };
		if (!v || typeof v !== 'object' || Array.isArray(v)) return null;
		var cles = Object.keys(v).filter(function (k) { return enCartes(v[k]); });
		if (cles.length !== 1) return null;
		var reste = {};
		Object.keys(v).forEach(function (k) { if (k !== cles[0]) reste[k] = v[k]; });
		return { liste: v[cles[0]], reste: reste };
	}
	function rendreValeur(v) {
		var bloc = document.createElement('div');
		bloc.className = 'ustack-json';
		var lc = listeDeCartes(v);
		if (!lc) {
			var pre = document.createElement('pre');
			pre.className = 'ustack-json-pre';
			pre.textContent = JSON.stringify(v, null, 2);
			bloc.appendChild(pre);
			return bloc;
		}
		Object.keys(lc.reste).forEach(function (k) {
			var meta = document.createElement('div');
			meta.className = 'ustack-carte-meta';
			meta.textContent = k + ' : ' + (typeof lc.reste[k] === 'string' ? lc.reste[k] : JSON.stringify(lc.reste[k]));
			bloc.appendChild(meta);
		});
		v = lc.liste;
		v.forEach(function (x, i) {
			var champTitre = premierChamp(x, CHAMPS_TITRE), champTexte = premierChamp(x, CHAMPS_TEXTE);
			var carte = document.createElement('details');
			carte.className = 'ustack-carte';
			if (v.length === 1) carte.open = true;
			var titre = document.createElement('summary');
			titre.textContent = (i + 1) + '. ' + (champTitre ? x[champTitre] : 'T\u00e2che');
			carte.appendChild(titre);
			var texte = document.createElement('div');
			texte.className = 'ustack-carte-texte';
			texte.textContent = x[champTexte];
			carte.appendChild(texte);
			var autres = Object.keys(x).filter(function (k) { return k !== champTitre && k !== champTexte; });
			if (autres.length) {
				var meta = document.createElement('div');
				meta.className = 'ustack-carte-meta';
				meta.textContent = autres.map(function (k) {
					return k + ' : ' + (typeof x[k] === 'string' ? x[k] : JSON.stringify(x[k]));
				}).join(' \u00b7 ');
				carte.appendChild(meta);
			}
			bloc.appendChild(carte);
		});
		return bloc;
	}
	// cache val (laisse a Svelte) et ajoute apres lui le rendu lisible, avec un lien « brut » / « lisible »
	function remplacer(val, v) {
		var conteneur = document.createElement('div');
		conteneur.className = 'ustack-json ustack-json-bascule';
		var rendu = rendreValeur(v);
		conteneur.appendChild(rendu);
		var brut = document.createElement('button');
		brut.type = 'button';
		brut.className = 'ustack-brut';
		brut.textContent = 'brut';
		brut.addEventListener('click', function (e) {
			e.preventDefault(); e.stopPropagation();
			var lisible = val.style.display === 'none';
			val.style.display = lisible ? '' : 'none';
			rendu.style.display = lisible ? 'none' : '';
			conteneur.style.flex = lisible ? '0 0 auto' : '';
			brut.textContent = lisible ? 'lisible' : 'brut';
		});
		conteneur.appendChild(brut);
		val.style.display = 'none';
		val.parentNode.insertBefore(conteneur, val.nextSibling);
	}
	function rendreEntrees() {
		var appels = document.querySelectorAll('[id$="-tool-call"]');
		for (var a = 0; a < appels.length; a++) {
			var spans = appels[a].querySelectorAll('div > span:last-child');
			for (var i = 0; i < spans.length; i++) {
				var val = spans[i];
				var ligne = val.parentNode;
				var enfants = [].filter.call(ligne.children, function (c) { return !/ustack-json-bascule/.test(c.className); });
				if (enfants.length !== 2 || enfants[0].tagName !== 'SPAN' || enfants[1] !== val) continue;
				var texte = val.textContent;
				if (val.getAttribute('data-ustack-vu') === texte) continue;
				val.setAttribute('data-ustack-vu', texte);
				var ancien = ligne.querySelector('.ustack-json-bascule');
				if (ancien) ancien.parentNode.removeChild(ancien);
				val.style.display = '';
				var t = texte.trim();
				if (t.length < 3 || (t.charAt(0) !== '[' && t.charAt(0) !== '{')) continue;
				var v;
				try { v = JSON.parse(t); } catch (e) { continue; }
				if (!v || typeof v !== 'object') continue;
				remplacer(val, v);
			}
			// Sortie : deja indentee par Open WebUI ; on ne la remplace que si elle contient une liste de resultats
			var pres = appels[a].querySelectorAll('pre:not(.ustack-json-pre)');
			for (var j = 0; j < pres.length; j++) {
				var pre = pres[j], tp = pre.textContent;
				if (pre.getAttribute('data-ustack-vu') === tp) continue;
				pre.setAttribute('data-ustack-vu', tp);
				var suivant = pre.nextSibling;
				if (suivant && suivant.className && /ustack-json-bascule/.test(suivant.className)) suivant.parentNode.removeChild(suivant);
				pre.style.display = '';
				var vo;
				try { vo = JSON.parse(tp.trim()); } catch (e) { continue; }
				if (listeDeCartes(vo)) remplacer(pre, vo);
			}
		}
	}

	window.__ustackRendreEntrees = rendreEntrees; // pour ./stack test-interface
	window.__ustackEtat = function () { return { modelesCharges: modelesCharges, choisi: modeleChoisi(), filtres: Object.keys(filtresChoisis()) }; };

	// ------------------------------------------------------------ erreurs lisibles
	// Le bloc d'erreur d'une reponse (#response-content-container > div commencant par une icone, texte en
	// Markdown) affiche le message brut de LiteLLM ou d'Open WebUI, en anglais et avec les noms internes des
	// modeles. On le remplace par une phrase claire ; le texte d'origine reste visible pour l'administrateur
	// seulement (« Details techniques »).
	var ERREURS = [
		[/context.?length|maximum context|too many tokens|prompt is too long|context window/i, 'Cette conversation est devenue trop longue pour l’assistant.',
			'Ouvrez une nouvelle conversation : vos notes et vos mémoires sont conservées.'],
		[/\b429\b|rate.?limit|too many requests|budget|quota/i, 'Beaucoup de demandes en même temps.',
			'Patientez quelques secondes puis réessayez avec le bouton ↻ sous ce message.'],
		[/time.?out|timed out|deadline/i, 'La réponse a pris trop de temps.',
			'Réessayez avec le bouton ↻ ; pour une tâche très longue, découpez-la en plusieurs demandes.'],
		[/out of memory|\bOOM\b|CUDA/i, 'Le serveur manque momentanément de mémoire.',
			'Réessayez dans une minute avec le bouton ↻.'],
		[/cancel/i, 'Tâche annulée.', ''],
		[/connection|connexion|unavailable|indisponible|\b50[234]\b|InternalServerError|ServiceUnavailable|APIConnection|not found|model group|fallback/i,
			'L’assistant est momentanément indisponible (redémarrage ou maintenance).',
			'Réessayez dans une minute avec le bouton ↻. Si cela continue, utilisez « Signaler un problème » sous ce message.']
	];
	var DEFAUT_ERREUR = ['Une erreur est survenue.', 'Réessayez avec le bouton ↻. Si cela continue, utilisez « Signaler un problème » sous ce message.'];
	var estAdmin = null;
	function chargerRole() {
		if (estAdmin !== null || !jeton()) return;
		estAdmin = false;
		fetchOrigine.call(window, '/api/v1/auths/', { headers: { Authorization: 'Bearer ' + jeton() } })
			.then(function (r) { return r.ok ? r.json() : null; })
			.then(function (u) { estAdmin = !!(u && u.role === 'admin'); vus = {}; rendreErreurs(true); })
			.catch(function () { estAdmin = null; });
	}
	var vus = {};
	function rendreErreurs(force) {
		var blocs = document.querySelectorAll('#response-content-container > div');
		for (var i = 0; i < blocs.length; i++) {
			var bloc = blocs[i];
			var ico = bloc.firstElementChild;
			var prose = bloc.querySelector(':scope > .markdown-prose');
			if (!ico || ico.tagName.toLowerCase() !== 'svg' || !prose) continue;
			var paras = Array.prototype.map.call(prose.children, function (c) { return c.textContent.trim(); }).filter(function (x) { return x; });
			var brut = (paras.length ? paras.join('\n\n') : prose.textContent).trim();
			if (!brut) continue;
			var deja = bloc.querySelector(':scope > .ustack-erreur');
			if (deja && !force && deja.getAttribute('data-brut') === brut) continue;
			if (deja) deja.parentNode.removeChild(deja);
			var choix = DEFAUT_ERREUR;
			for (var k = 0; k < ERREURS.length; k++) if (ERREURS[k][0].test(brut)) { choix = [ERREURS[k][1], ERREURS[k][2]]; break; }
			var div = document.createElement('div');
			div.className = 'ustack-erreur';
			div.setAttribute('data-brut', brut);
			var t = document.createElement('div');
			t.className = 'ustack-erreur-titre';
			t.textContent = choix[0];
			div.appendChild(t);
			if (choix[1]) { var c = document.createElement('div'); c.textContent = choix[1]; div.appendChild(c); }
			if (estAdmin) {
				var d = document.createElement('details');
				var sm = document.createElement('summary');
				sm.textContent = 'Détails techniques (visible par les administrateurs)';
				var pre = document.createElement('pre');
				pre.textContent = brut;
				d.appendChild(sm); d.appendChild(pre); div.appendChild(d);
			}
			prose.style.display = 'none';
			bloc.appendChild(div);
		}
	}
	window.__ustackRendreErreurs = rendreErreurs; // pour ./stack test-interface

	// ------------------------------------------------------------ envoi du message
	var fetchOrigine = window.fetch;
	window.fetch = function (ressource, options) {
		try {
			var url = typeof ressource === 'string' ? ressource : (ressource && ressource.url) || '';
			var methode = ((options && options.method) || (ressource && ressource.method) || 'GET').toUpperCase();
			var cles = Object.keys(etat);
			if (cles.length && methode === 'POST' && /\/api\/chat\/completions(\?|$)/.test(url) &&
				options && typeof options.body === 'string') {
				var corps = JSON.parse(options.body);
				var ids = Array.isArray(corps.filter_ids) ? corps.filter_ids.slice() : [];
				cles.forEach(function (cle) {
					var b = BOUTONS.filter(function (x) { return x.cle === cle; })[0];
					var id = b && b.filtres[etat[cle]];
					if (id && ids.indexOf(id) < 0) ids.push(id);
				});
				corps.filter_ids = ids;
				options = Object.assign({}, options, { body: JSON.stringify(corps) });
				etat = {};          // impose pour CE message : les boutons s'eteignent
				fermerMenu();
				setTimeout(peindreTout, 0);
			}
		} catch (e) { /* en cas de doute, la requete part telle quelle */ }
		return fetchOrigine.call(window, ressource, options);
	};


	// ------------------------------------------------------------ menu « ? » : aide, mes images, liens administrateur
	// Bouton flottant en bas a droite (independant de la structure de la page, donc robuste aux mises a jour).
	// Les adresses des services sont deduites de celle d'Open WebUI : chat-ai.<domaine> -> automatisation.<domaine>...
	function baseDomaine() {
		var h = location.hostname;
		return /^chat-ai\./.test(h) ? { base: h.replace(/^chat-ai\./, ''), port: location.port ? ':' + location.port : '' } : null;
	}
	function lienService(sousDomaine) {
		var b = baseDomaine();
		return b ? location.protocol + '//' + sousDomaine + '.' + b.base + b.port : null;
	}
	function menuAide() {
		if (document.getElementById('ustack-aide') || !document.body) return;
		var boite = document.createElement('div');
		boite.id = 'ustack-aide';
		var btn = document.createElement('button');
		btn.id = 'ustack-aide-btn';
		btn.type = 'button';
		btn.textContent = '?';
		btn.setAttribute('aria-label', 'Aide');
		btn.title = 'Aide';
		var menu = document.createElement('div');
		menu.id = 'ustack-aide-menu';
		menu.style.display = 'none';
		function ajouter(texte, url) {
			if (!url) return;
			var a = document.createElement('a');
			a.href = url; a.target = '_blank'; a.rel = 'noopener'; a.textContent = texte;
			menu.appendChild(a);
		}
		function titre(texte) {
			var t = document.createElement('div');
			t.className = 'ustack-aide-titre'; t.textContent = texte;
			menu.appendChild(t);
		}
		function remplir() {
			menu.innerHTML = '';
			ajouter('Guide d\u2019utilisation', '/static/aide.html');
			ajouter('Mes images', '/static/mes-images.html');
			if (estAdmin) {
				titre('Administration');
				ajouter('Automatisations (n8n)', lienService('automatisation'));
				ajouter('Suivi des appels (Langfuse)', lienService('suivi-ia'));
				ajouter('Conteneurs (Portainer)', lienService('admin'));
				ajouter('Passerelle des mod\u00e8les (LiteLLM)', lienService('api') && lienService('api') + '/ui');
				ajouter('Images (ComfyUI)', lienService('images'));
				ajouter('Stockage (S3)', lienService('stockage'));
				ajouter('Fonctions et outils', '/admin/functions');
			}
		}
		btn.addEventListener('click', function (e) {
			e.stopPropagation();
			if (menu.style.display === 'none') { chargerRole(); remplir(); menu.style.display = 'block'; } else menu.style.display = 'none';
		});
		document.addEventListener('click', function () { menu.style.display = 'none'; });
		boite.appendChild(menu);
		boite.appendChild(btn);
		document.body.appendChild(boite);
	}

	try { menuAide(); } catch (e) { /* rien */ }
	installer();
	chargerModeles();
	setTimeout(chargerModeles, 4000); // apres la connexion, le jeton n'existe parfois pas encore au chargement
})();
