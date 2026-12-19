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
// JavaScript simple (pas de syntaxe recente) pour les anciens navigateurs. Version : 1.6.3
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
	var sansSuivis = {};     // id du modele -> true : agent sans questions de suivi (meta.suivis false, manifest questions_suivi)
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
		'#ustack-agents{position:fixed;right:14px;bottom:56px;z-index:40;font:13px/1.35 system-ui,sans-serif}' +
		'#ustack-agents-btn{height:34px;padding:0 12px;border-radius:9999px;border:1px solid rgba(128,128,128,.35);background:rgba(255,255,255,.92);color:#333;cursor:pointer;font-size:12.5px;font-weight:600;box-shadow:0 1px 4px rgba(0,0,0,.15)}' +
		'.dark #ustack-agents-btn{background:rgba(40,40,40,.95);color:#eee}' +
		'#ustack-agents-menu{position:absolute;right:0;bottom:42px;min-width:220px;max-height:60vh;overflow:auto;padding:6px;border-radius:12px;border:1px solid rgba(128,128,128,.3);background:#fff;color:#222;box-shadow:0 4px 18px rgba(0,0,0,.2)}' +
		'.dark #ustack-agents-menu{background:#262626;color:#eee}' +
		'#ustack-agents-menu a{display:block;padding:7px 10px;border-radius:8px;color:inherit;text-decoration:none}' +
		'#ustack-agents-menu a:hover{background:rgba(128,128,128,.18)}' +
		'#ustack-agents-menu .ustack-agents-titre{padding:6px 10px 2px;font-size:11px;opacity:.6;text-transform:uppercase;letter-spacing:.04em}' +
		'@media (max-width:768px){#ustack-agents{display:none}}' +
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
				sansSuivis = {};
				liste.forEach(function (m) {
					var f = {};
					(m.filters || []).forEach(function (x) { if (x && x.id) f[x.id] = true; });
					filtresModeles[m.id] = f;
					var meta = (m.info && m.info.meta) || {};
					if (meta.suivis === false) sansSuivis[m.id] = true;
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
		setTimeout(function () { prevu = false; installer(); peindreTout(); try { rendreEntrees(); } catch (e) { /* rien */ } try { chargerRole(); rendreErreurs(false); } catch (e) { /* rien */ } try { menuAide(); } catch (e) { /* rien */ } try { menuAgents(); } catch (e) { /* rien */ } }, 120);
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
	window.__ustackSansSuivis = function () { return Object.keys(sansSuivis); }; // pour ./stack test-interface

	// ------------------------------------------------------------ envoi du message
	var fetchOrigine = window.fetch;
	window.fetch = function (ressource, options) {
		try {
			var url = typeof ressource === 'string' ? ressource : (ressource && ressource.url) || '';
			var methode = ((options && options.method) || (ressource && ressource.method) || 'GET').toUpperCase();
			var cles = Object.keys(etat);
			// Agent sans questions de suivi : la demande de generation (background_tasks) est retiree a l'envoi.
			if (methode === 'POST' && /\/api\/chat\/completions(\?|$)/.test(url) && options &&
				typeof options.body === 'string' && options.body.indexOf('"background_tasks"') !== -1) {
				var c0 = JSON.parse(options.body);
				if (c0.model && sansSuivis[c0.model] && c0.background_tasks && c0.background_tasks.follow_up_generation) {
					c0.background_tasks.follow_up_generation = false;
					options = Object.assign({}, options, { body: JSON.stringify(c0) });
				}
			}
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
			// Seulement ce qui sert au client. Liens n8n et Portainer : guide.json (scripts/guide-interface.py),
			// calcules depuis .env (adresses LAN, jamais devinees depuis l'adresse publique du chat).
			menu.innerHTML = '';
			ajouter('Guide d\u2019utilisation', '/static/aide.html');
			ajouter('Mes images', '/static/mes-images.html');
			var tuto = document.createElement('a');
			tuto.href = '#'; tuto.textContent = 'Revoir le tutoriel';
			tuto.addEventListener('click', function (e) {
				e.preventDefault(); menu.style.display = 'none';
				if (window.__ustackTuto) window.__ustackTuto(true);
			});
			menu.appendChild(tuto);
			if (estAdmin) {
				var l = (window.__ustackGuideData && window.__ustackGuideData.liens) || {};
				titre('Administration');
				ajouter('Automatisations (n8n)', l.n8n);
				ajouter('Fonctions', '/admin/functions');
				ajouter('Outils', '/workspace/tools');
				ajouter('Conteneurs (Portainer)', l.portainer);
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

	// ------------------------------------------------------------ bouton flottant « Mes agents » (au-dessus du « ? » : a gauche il masquait « Enregistrer »)
	// Liste deroulante des agents (guide.json) ; chaque entree mene a la fiche de l'agent (mes-agents.html?agent=id),
	// qui explique ce qu'il fait, ce qu'il ne sait pas faire et qui valide. Repli : page liste complete.
	function menuAgents() {
		if (document.getElementById('ustack-agents') || !document.body) return;
		var g = window.__ustackGuideData;
		if (!g || !g.agents || !g.agents.length) return;
		var boite = document.createElement('div');
		boite.id = 'ustack-agents';
		var btn = document.createElement('button');
		btn.id = 'ustack-agents-btn';
		btn.type = 'button';
		btn.textContent = 'Mes agents';
		btn.title = 'Mes agents';
		var menu = document.createElement('div');
		menu.id = 'ustack-agents-menu';
		menu.style.display = 'none';
		function remplir() {
			menu.innerHTML = '';
			var t = document.createElement('div');
			t.className = 'ustack-agents-titre'; t.textContent = 'Agents';
			menu.appendChild(t);
			var rang = function (a) { return a.entree && !a.admin ? 0 : a.admin ? 2 : 1; };
			g.agents.slice().sort(function (a, b) { return rang(a) - rang(b); }).forEach(function (a) {
				var link = document.createElement('a');
				link.href = '/static/mes-agents.html?agent=' + encodeURIComponent(a.id);
				link.textContent = a.nom + (a.admin ? ' (admin)' : '');
				link.title = a.description || '';
				menu.appendChild(link);
			});
			var plus = document.createElement('a');
			plus.href = '/static/mes-agents.html';
			plus.textContent = 'Tous les agents \u2192';
			menu.appendChild(plus);
		}
		btn.addEventListener('click', function (e) {
			e.stopPropagation();
			if (menu.style.display === 'none') { remplir(); menu.style.display = 'block'; } else menu.style.display = 'none';
		});
		document.addEventListener('click', function () { menu.style.display = 'none'; });
		boite.appendChild(menu);
		boite.appendChild(btn);
		document.body.appendChild(boite);
	}

	try { menuAide(); } catch (e) { /* rien */ }
	try { menuAgents(); } catch (e) { /* rien */ }
	installer();
	chargerModeles();
	setTimeout(chargerModeles, 4000); // apres la connexion, le jeton n'existe parfois pas encore au chargement
})();

// Marque et theme. Le nom vient de WEBUI_NAME (.env) : Open WebUI le renvoie sous la forme « Nom (Open WebUI) »
// dans /api/config. S'il vaut « Open WebUI » (variable vide), rien n'est change. Sinon : nom seul dans la barre
// laterale et l'onglet, icone /static/marque/icone.png a la place du logo Open WebUI. Licence Open WebUI,
// clause 4 : permis seulement pour une installation de 50 utilisateurs ou moins sur 30 jours glissants.
(function () {
	'use strict';
	if (window.__ustackMarque) return;
	window.__ustackMarque = true;

	// Mode sombre par defaut, une seule fois : l'utilisateur peut ensuite revenir au clair dans ses reglages.
	try {
		if (!localStorage.ustackThemeInit) {
			localStorage.ustackThemeInit = '1';
			if (!localStorage.theme || localStorage.theme === 'system') {
				localStorage.theme = 'dark';
				document.documentElement.classList.add('dark');
				document.documentElement.classList.remove('light');
			}
		}
	} catch (e) { /* rien */ }

	var SUFFIXE = ' (Open WebUI)';
	var ICONE = '/static/marque/icone.png';
	var nom = null;

	function propre(t) {
		return (t && nom && t.indexOf(SUFFIXE) !== -1) ? t.split(nom + SUFFIXE).join(nom) : t;
	}

	var vus = {}; // adresse d'image de modele -> true (logo d'origine) / false (image propre) / 'en cours'
	function estLogoOrigine(url) {
		if (!(url in vus)) {
			vus[url] = 'en cours';
			fetch(url, { credentials: 'include' }).then(function (r) {
				vus[url] = /\/static\/favicon\.png(\?|$)/.test(r.url);
				planifier();
			}).catch(function () { vus[url] = false; });
		}
		return vus[url] === true;
	}
	function marquerModele(el) {
		if (el.tagName === 'IMG') {
			var src = el.getAttribute('src') || '';
			if (src.indexOf('/models/model/profile/image') !== -1 && estLogoOrigine(src)) {
				el.removeAttribute('crossorigin');
				el.src = ICONE;
				el.classList.add('ustack-marque');
			}
			return;
		}
		var m = /url\(['"]?([^'")]*\/models\/model\/profile\/image[^'")]*)['"]?\)/.exec(el.getAttribute('style') || '');
		if (m && estLogoOrigine(m[1])) el.style.backgroundImage = "url('" + ICONE + "')";
	}

	function appliquer() {
		if (!nom) return;
		var el = document.getElementById('sidebar-webui-name');
		if (el && el.textContent.indexOf(SUFFIXE) !== -1) el.textContent = propre(el.textContent);
		if (document.title.indexOf(SUFFIXE) !== -1) document.title = propre(document.title);
		// Page de connexion (« Sign in to Nom (Open WebUI) ») : parcours du texte, sur cette page seulement
		// (dans les conversations, ce parcours a chaque mot recu serait trop couteux).
		if (location.pathname.indexOf('/auth') === 0 && document.body) {
			var w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null, false), t;
			while ((t = w.nextNode())) if (t.nodeValue.indexOf(SUFFIXE) !== -1) t.nodeValue = propre(t.nodeValue);
		}
		var imgs = document.querySelectorAll('img[src$="/static/favicon.png"], img[src$="/static/splash.png"], img[src$="/static/splash-dark.png"]');
		for (var i = 0; i < imgs.length; i++) {
			imgs[i].removeAttribute('crossorigin');
			imgs[i].src = ICONE;
			imgs[i].classList.add('ustack-marque');
		}
		// Modele sans image a lui : Open WebUI renvoie son propre logo (redirection vers /static/favicon.png) depuis
		// /models/model/profile/image, que le remplacement ci-dessus ne voit pas. On suit la redirection ; si elle
		// aboutit au logo d'origine, on met l'icone de la marque (celle des agents).
		var mod = document.querySelectorAll('img[src*="/models/model/profile/image"], [style*="/models/model/profile/image"]');
		for (var m = 0; m < mod.length; m++) marquerModele(mod[m]);
		var liens = document.querySelectorAll('link[rel~="icon"], link[rel="apple-touch-icon"]');
		for (var j = 0; j < liens.length; j++) {
			if (liens[j].getAttribute('href') !== ICONE) {
				liens[j].setAttribute('href', ICONE);
				liens[j].setAttribute('type', 'image/png');
			}
		}
	}

	var attente = null;
	function planifier() {
		if (attente) return;
		attente = setTimeout(function () { attente = null; appliquer(); }, 50);
	}

	fetch('/api/config', { credentials: 'include' }).then(function (r) { return r.ok ? r.json() : null; }).then(function (c) {
		var n = c && c.name;
		if (!n || n === 'Open WebUI' || n.indexOf(SUFFIXE) === -1) return; // pas de marque : interface d'origine
		nom = n.slice(0, n.length - SUFFIXE.length);
		appliquer();
		new MutationObserver(planifier).observe(document.documentElement,
			{ childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['src', 'style'] });
	}).catch(function () { /* rien */ });
})();

// Page d'accueil et tutoriel. Donnees : /static/marque/guide.json (scripts/guide-interface.py : agents, modeles de
// demande, skills metier avec titre francais, liens d'administration). Sur la page d'accueil (chemin « / »), sous la
// zone de saisie : une ligne d'astuces (/ $ # @) et deux tuiles deroulantes, « Modeles de demande » et « Skills ».
// Un clic sur un element tape sa commande (/devis, $seo) et choisit l'entree EXACTE dans la liste d'Open WebUI :
// son formulaire habituel s'ouvre. Les modeles restent aussi dans « / ». Tutoriel : bulles a la premiere visite
// (localStorage ustackTutoVu), relancable depuis le menu « ? » et le guide ; il finit sur le guide.
(function () {
	'use strict';
	if (window.__ustackAccueil) return;
	window.__ustackAccueil = true;

	var guide = null, skillsLisibles = null;
	function jeton() { try { return localStorage.token || ''; } catch (e) { return ''; } }
	function el(tag, cls, texte) {
		var e = document.createElement(tag);
		if (cls) e.className = cls;
		if (texte != null) e.textContent = texte;
		return e;
	}

	fetch('/static/marque/guide.json', { cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : null; })
		.then(function (g) { guide = g; window.__ustackGuideData = g; planifier(); }).catch(function () { /* rien */ });
	function chargerSkills() {
		if (skillsLisibles || !jeton()) return;
		skillsLisibles = {};
		fetch('/api/v1/skills/', { headers: { Authorization: 'Bearer ' + jeton() } })
			.then(function (r) { return r.ok ? r.json() : []; })
			.then(function (l) { (l || []).forEach(function (s) { skillsLisibles[s.id] = true; }); var b = document.getElementById('ustack-tuiles'); if (b) b.remove(); planifier(); })
			.catch(function () { skillsLisibles = null; });
	}

	// Tape « /devis » ou « $seo » dans la zone de saisie, puis clique l'entree exacte de la liste d'Open WebUI.
	function commande(texte) {
		var saisie = document.getElementById('chat-input');
		if (!saisie) return;
		saisie.focus();
		// curseur a la fin : la liste d'Open WebUI ne s'ouvre que pour le mot sous le curseur
		var sel = window.getSelection(), fin = document.createRange();
		fin.selectNodeContents(saisie); fin.collapse(false); sel.removeAllRanges(); sel.addRange(fin);
		if ((saisie.textContent || '').trim()) document.execCommand('insertText', false, ' ');
		document.execCommand('insertText', false, texte);
		var nom = texte.slice(1), essais = 0;
		(function chercher() {
			var b = [].filter.call(document.querySelectorAll('button'), function (x) {
				var t = (x.textContent || '').trim();
				return !x.closest('#ustack-tuiles') && (t === nom || t.indexOf(nom + ' ') === 0 || t.indexOf(nom + '\n') === 0);
			})[0];
			if (b) { b.click(); return; }
			if (++essais < 15) setTimeout(chercher, 100);
		})();
	}

	function tuile(id, titre, compte, remplir) {
		var t = el('div', 'ustack-tuile');
		t.id = id;
		var tete = el('button', 'ustack-tuile-tete');
		tete.type = 'button';
		tete.setAttribute('aria-expanded', 'false');
		tete.appendChild(el('span', '', titre));
		tete.appendChild(el('span', 'ustack-tuile-compte', String(compte)));
		tete.appendChild(el('span', 'ustack-tuile-fleche', '▾'));
		var corps = el('div', 'ustack-tuile-corps');
		corps.hidden = true;
		tete.addEventListener('click', function () {
			var ouvrir = corps.hidden;
			var toutes = document.querySelectorAll('#ustack-tuiles .ustack-tuile');
			for (var i = 0; i < toutes.length; i++) { toutes[i].querySelector('.ustack-tuile-corps').hidden = true; toutes[i].classList.remove('ouverte'); toutes[i].querySelector('.ustack-tuile-tete').setAttribute('aria-expanded', 'false'); }
			if (ouvrir) {
				if (!corps.firstChild) remplir(corps);
				corps.hidden = false; t.classList.add('ouverte'); tete.setAttribute('aria-expanded', 'true');
				var champ = corps.querySelector('.ustack-recherche'); if (champ) champ.focus();
			}
		});
		t.appendChild(tete);
		t.appendChild(corps);
		return t;
	}
	// Sans accents ni majuscules : « Reunion » trouve « réunion »
	function plat(t) { return String(t || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, ''); }
	function groupes(corps, elements, cle, libelle, cmd, aide) {
		var ordre = [], par = {};
		// Barre de recherche : nom, commande, theme et debut du texte ; Entree ouvre le premier resultat
		var chercher = el('input', 'ustack-recherche');
		chercher.type = 'search'; chercher.placeholder = 'Rechercher (ex. devis, relance, réunion)…';
		chercher.setAttribute('aria-label', 'Rechercher');
		corps.appendChild(chercher);
		var vide = el('div', 'ustack-recherche-vide', 'Aucun résultat.');
		vide.hidden = true;
		corps.appendChild(vide);
		function filtrer() {
			var mots = plat(chercher.value).split(/\s+/).filter(Boolean), total = 0;
			var blocs = corps.querySelectorAll('.ustack-groupe');
			for (var i = 0; i < blocs.length; i++) {
				var vus = 0, bs = blocs[i].querySelectorAll('.ustack-puce');
				for (var j = 0; j < bs.length; j++) {
					var ok = mots.every(function (m) { return bs[j].dataset.cherche.indexOf(m) >= 0; });
					bs[j].hidden = !ok; if (ok) vus++;
				}
				blocs[i].hidden = !vus; total += vus;
			}
			vide.hidden = total > 0;
		}
		chercher.addEventListener('input', filtrer);
		chercher.addEventListener('keydown', function (ev) {
			if (ev.key !== 'Enter') return;
			// Meilleur resultat : nom egal ou commençant par la recherche, puis nom contenant, puis nom le plus court
			var q = plat(chercher.value).trim(), best = null, bestScore = 1e9;
			var vis = corps.querySelectorAll('.ustack-puce:not([hidden])');
			for (var i = 0; i < vis.length; i++) {
				var n = plat(vis[i].textContent), sc = n === q ? 0 : n.indexOf(q) === 0 ? 1000 + n.length : n.indexOf(q) > 0 ? 2000 + n.length : 3000 + n.length;
				if (sc < bestScore) { bestScore = sc; best = vis[i]; }
			}
			if (best) { ev.preventDefault(); best.click(); }
		});
		elements.forEach(function (x) { var g = x[cle]; if (!par[g]) { par[g] = []; ordre.push(g); } par[g].push(x); });
		ordre.forEach(function (g) {
			var bloc = el('div', 'ustack-groupe');
			bloc.appendChild(el('div', 'ustack-groupe-titre', g));
			var puces = el('div', 'ustack-puces');
			par[g].forEach(function (x) {
				var b = el('button', 'ustack-puce', libelle(x));
				b.type = 'button';
				b.title = aide(x);
				b.dataset.cherche = plat([libelle(x), cmd(x), g, x.mots].join(' '));
				b.addEventListener('click', function () { commande(cmd(x)); });
				puces.appendChild(b);
			});
			bloc.appendChild(puces);
			corps.appendChild(bloc);
		});
	}


	// Accueil de l'administrateur : tant que la « Fiche entreprise » (filtre fiche_entreprise, valves ACTIVITE et
	// GLOSSAIRE) est vide, une carte invite a la remplir ici, sans passer par l'Espace admin. Un utilisateur qui n'est
	// pas administrateur recoit un refus de l'API : rien ne s'affiche. « Plus tard » la masque (7 jours).
	function ficheAccueil(boite) {
		var cle = 'ustackFicheMasquee';
		try { var m = Number(localStorage.getItem(cle) || 0); if (m && Date.now() - m < 7 * 864e5) return; } catch (e) { return; }
		var base = '/api/v1/functions/id/fiche_entreprise/valves';
		var url = base;
		var perso = false;  // true : fiche PERSONNELLE d'un utilisateur non administrateur (valves utilisateur)
		var h = { Authorization: 'Bearer ' + jeton(), 'Content-Type': 'application/json' };
		fetch(url, { headers: h }).then(function (r) {
			if (r.ok) return r.json();
			// Non administrateur : l'API des valves de l'installation est refusee, il a sa propre fiche (valves utilisateur).
			perso = true; url = base + '/user';
			return fetch(url, { headers: h }).then(function (r2) { return r2.ok ? r2.json() : null; });
		}).then(function (v) {
			if (!v || (v.ACTIVITE || '').trim() || (v.GLOSSAIRE || '').trim() || document.getElementById('ustack-fiche')) return;
			var carte = el('div', '');
			carte.id = 'ustack-fiche';
			carte.appendChild(el('div', 'ustack-fiche-titre', 'Présentez votre entreprise à l’assistant'));
			carte.appendChild(el('div', 'ustack-fiche-aide', perso
				? 'Une fois, pour vous : il écrira dans votre ton, connaîtra votre métier et écrira correctement vos mots. Cette fiche ne concerne que vos conversations.'
				: 'Une fois, pour toute l’équipe : il écrira dans votre ton, connaîtra vos métiers et écrira correctement vos mots (les dictées vocales aussi).'));
			var a = el('textarea', 'ustack-fiche-champ'); a.rows = 3; a.placeholder = 'Qui êtes-vous ? Nom, métier, clients, ton à employer (ex. « Boutique de jouets à Lyon, ton chaleureux, on vouvoie »).';
			var g = el('textarea', 'ustack-fiche-champ'); g.rows = 3; g.placeholder = 'Mots à connaître, un par ligne, avec les écritures fautives si besoin (ex. « Lego (les go, l’ego) »).';
			var etat = el('span', 'ustack-fiche-etat', '');
			var ok = el('button', 'ustack-fiche-ok', 'Enregistrer'); ok.type = 'button';
			var plus = el('button', 'ustack-fiche-plus', 'Plus tard'); plus.type = 'button';
			plus.addEventListener('click', function () { try { localStorage.setItem(cle, String(Date.now())); } catch (e) { /* rien */ } carte.remove(); });
			ok.addEventListener('click', function () {
				if (!a.value.trim() && !g.value.trim()) { etat.textContent = 'Rien à enregistrer.'; return; }
				ok.disabled = true; etat.textContent = 'Enregistrement…';
				fetch(url + '/update', { method: 'POST', headers: h, body: JSON.stringify(perso ? { ACTIVITE: a.value.trim(), GLOSSAIRE: g.value.trim() } : { ACTIVITE: a.value.trim(), GLOSSAIRE: g.value.trim(), priority: v.priority || 0 }) })
					.then(function (r) { if (!r.ok) throw new Error(r.status); etat.textContent = perso ? '✅ Enregistré.' : '✅ Enregistré. Modifiable dans Espace admin, Fonctions, Fiche entreprise.'; setTimeout(function () { carte.remove(); }, 3500); })
					.catch(function () { ok.disabled = false; etat.textContent = 'Échec de l’enregistrement.'; });
			});
			// Option : parler au lieu d'ecrire. Micro -> transcription (service stt, via Open WebUI) -> agent interne
			// « fiche-entreprise » qui range ce qui a ete dit dans les deux champs. Rien n'est enregistre sans clic.
			var parler = el('button', 'ustack-fiche-parler', '🎙 Parler au lieu d’écrire'); parler.type = 'button';
			var rec = null, morceaux = [];
			function arreter() { if (rec && rec.state !== 'inactive') rec.stop(); }
			function ranger(texte) {
				etat.textContent = 'Je range ce que vous avez dit…';
				fetch('/api/chat/completions', { method: 'POST', headers: h, body: JSON.stringify({ model: 'fiche-entreprise', stream: false,
					messages: [{ role: 'user', content: '<dictee>\n' + texte + '\n</dictee>' }] }) })
					.then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
					.then(function (j) {
						var brut = (((j.choices || [])[0] || {}).message || {}).content || '';
						var m = brut.match(/\{[\s\S]*\}/);
						var o = JSON.parse(m ? m[0] : brut);
						a.value = [a.value.trim(), String(o.activite || '').trim()].filter(Boolean).join('\n');
						g.value = [g.value.trim(), String(o.glossaire || '').trim()].filter(Boolean).join('\n');
						etat.textContent = 'Relisez, corrigez si besoin, puis Enregistrer.';
					})
					.catch(function () { etat.textContent = 'Je n’ai pas réussi à ranger la dictée : réessayez ou écrivez.'; })
					.then(function () { parler.disabled = false; parler.textContent = '🎙 Parler au lieu d’écrire'; });
			}
			parler.addEventListener('click', function () {
				if (rec && rec.state === 'recording') { arreter(); return; }
				if (!navigator.mediaDevices || !window.MediaRecorder) { etat.textContent = 'Micro indisponible sur ce navigateur : écrivez.'; return; }
				navigator.mediaDevices.getUserMedia({ audio: true }).then(function (flux) {
					morceaux = []; rec = new MediaRecorder(flux);
					rec.ondataavailable = function (e) { if (e.data && e.data.size) morceaux.push(e.data); };
					rec.onstop = function () {
						flux.getTracks().forEach(function (t) { t.stop(); });
						parler.disabled = true; parler.textContent = '…';
						etat.textContent = 'Transcription…';
						var fd = new FormData();
						fd.append('file', new Blob(morceaux, { type: rec.mimeType || 'audio/webm' }), 'fiche.webm');
						fetch('/api/v1/audio/transcriptions', { method: 'POST', headers: { Authorization: 'Bearer ' + jeton() }, body: fd })
							.then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
							.then(function (j) { var t = (j.text || '').trim(); if (!t) throw new Error('vide'); ranger(t); })
							.catch(function () { parler.disabled = false; parler.textContent = '🎙 Parler au lieu d’écrire'; etat.textContent = 'Je n’ai rien entendu : réessayez ou écrivez.'; });
					};
					rec.start(); parler.textContent = '⏹ Terminer'; etat.textContent = 'Je vous écoute… présentez votre entreprise, vos clients, votre ton, vos mots particuliers.';
				}).catch(function () { etat.textContent = 'Micro refusé ou absent : écrivez.'; });
			});
			var ligne = el('div', 'ustack-fiche-ligne');
			ligne.appendChild(parler); ligne.appendChild(ok); ligne.appendChild(plus); ligne.appendChild(etat);
			carte.appendChild(a); carte.appendChild(g); carte.appendChild(ligne);
			boite.insertBefore(carte, boite.firstChild);
		}).catch(function () { /* rien */ });
	}

	function accueil() {
		var existe = document.getElementById('ustack-tuiles');
		if (location.pathname !== '/') { if (existe) existe.remove(); return; }
		var saisie = document.getElementById('chat-input');
		var form = saisie && saisie.closest('form');
		if (!form || !guide) return;
		if (existe && existe.previousElementSibling === form) return;
		if (existe) existe.remove();
		chargerSkills();
		var boite = el('div', '');
		boite.id = 'ustack-tuiles';
		var astuces = el('div', 'ustack-astuces');
		astuces.innerHTML = 'Astuces : <kbd>/</kbd> modèles de demande · <kbd>$</kbd> skills · <kbd>#</kbd> dossiers, connaissances et fichiers · <kbd>@</kbd> agents';
		boite.appendChild(astuces);
		var rangee = el('div', 'ustack-tuiles-rangee');
		var prompts = guide.prompts || [];
		if (prompts.length) {
			rangee.appendChild(tuile('ustack-tuile-prompts', 'Modèles de demande', prompts.length, function (c) {
				groupes(c, prompts, 'theme', function (p) { return p.nom; }, function (p) { return '/' + p.commande; },
					function (p) { return '/' + p.commande + ' : ouvre le formulaire'; });
			}));
		}
		var skills = (guide.skills || []).filter(function (s) { return !skillsLisibles || !Object.keys(skillsLisibles).length || skillsLisibles[s.id]; });
		if (skills.length) {
			rangee.appendChild(tuile('ustack-tuile-skills', 'Skills', skills.length, function (c) {
				groupes(c, skills, 'agent', function (s) { return s.titre; }, function (s) { return '$' + s.id; },
					function (s) { return 'Applique ce savoir-faire à votre message ($' + s.id + ')'; });
			}));
		}
		boite.appendChild(rangee);
		form.parentNode.insertBefore(boite, form.nextSibling);
		ficheAccueil(boite);
		if (window.__ustackTuto) window.__ustackTuto(false);
	}

	// Tutoriel en bulles
	var ETAPES = [
		{ cible: function () { var s = document.getElementById('chat-input'); return s && s.closest('form'); },
		  titre: 'Bienvenue !', texte: 'Écrivez ici ce que vous voulez, comme à un collègue : une question, un texte à rédiger, un document à analyser (glissez-le dans la fenêtre).' },
		{ cible: function () { return document.getElementById('ustack-boutons'); },
		  titre: 'Les boutons', texte: 'Ils imposent un outil pour un message : créer une image, livrer un Word ou un PDF, chercher sur internet… Ils s’éteignent après l’envoi.' },
		{ cible: function () { return document.querySelector('#ustack-tuiles .ustack-tuiles-rangee'); },
		  titre: 'Partez d’un modèle', texte: 'Ouvrez « Modèles de demande » : devis, compte rendu, relance… Un formulaire prépare le texte pour vous. Les « Skills » ajoutent un savoir-faire précis.' },
		{ cible: function () { return document.getElementById('ustack-aide-btn'); },
		  titre: 'Le menu « ? »', texte: 'Le guide, vos images, et ce tutoriel si vous voulez le revoir.' },
		{ cible: null, titre: 'Pour aller plus loin', texte: 'Le guide présente chaque agent, ce qu’il sait faire et les raccourcis. Administrateur ? Remplissez la « Fiche entreprise » (Espace admin, Fonctions, roue dentée) : votre activité, votre ton et votre glossaire serviront à toute l’équipe.', fin: true }
	];
	var tutoEnCours = false;
	window.__ustackTuto = function (forcer) {
		if (tutoEnCours || location.pathname !== '/') return;
		try { if (!forcer && localStorage.ustackTutoVu) return; } catch (e) { return; }
		if (!document.getElementById('ustack-tuiles') || !jeton()) return;
		tutoEnCours = true;
		var i = 0, voile = el('div', ''), bulle = el('div', ''), lueur = null;
		voile.id = 'ustack-tuto-voile'; bulle.id = 'ustack-tuto';
		document.body.appendChild(voile); document.body.appendChild(bulle);
		function finir() {
			try { localStorage.ustackTutoVu = '1'; } catch (e) { /* rien */ }
			if (lueur) lueur.classList.remove('ustack-tuto-cible');
			voile.remove(); bulle.remove(); tutoEnCours = false;
			window.removeEventListener('resize', placer);
		}
		function placer() {
			var e = ETAPES[i], c = e.cible && e.cible();
			if (lueur) lueur.classList.remove('ustack-tuto-cible');
			lueur = c || null;
			if (!c) { bulle.style.left = '50%'; bulle.style.top = '50%'; bulle.style.transform = 'translate(-50%,-50%)'; return; }
			c.classList.add('ustack-tuto-cible');
			c.scrollIntoView({ block: 'nearest' });
			var r = c.getBoundingClientRect(), h = bulle.offsetHeight, w = bulle.offsetWidth;
			var haut = r.top - h - 14 > 8 ? r.top - h - 14 : Math.min(window.innerHeight - h - 8, r.bottom + 14);
			var gauche = Math.max(8, Math.min(window.innerWidth - w - 8, r.left + r.width / 2 - w / 2));
			bulle.style.transform = ''; bulle.style.left = gauche + 'px'; bulle.style.top = haut + 'px';
		}
		function montrer() {
			while (i < ETAPES.length && ETAPES[i].cible && !ETAPES[i].cible()) i++; // etape absente : on passe
			if (i >= ETAPES.length) { finir(); return; }
			var e = ETAPES[i];
			bulle.innerHTML = '';
			bulle.appendChild(el('div', 'ustack-tuto-etape', (i + 1) + ' / ' + ETAPES.length));
			bulle.appendChild(el('div', 'ustack-tuto-titre', e.titre));
			bulle.appendChild(el('p', '', e.texte));
			var actions = el('div', 'ustack-tuto-actions');
			var passer = el('button', 'ustack-tuto-passer', e.fin ? 'Fermer' : 'Passer');
			passer.type = 'button'; passer.addEventListener('click', finir);
			var suivant = el('button', 'ustack-tuto-suivant', e.fin ? 'Ouvrir le guide' : 'Suivant');
			suivant.type = 'button';
			suivant.addEventListener('click', function () {
				if (e.fin) { finir(); window.open('/static/aide.html', '_blank', 'noopener'); return; }
				i++; montrer();
			});
			actions.appendChild(passer); actions.appendChild(suivant);
			bulle.appendChild(actions);
			placer();
			suivant.focus();
		}
		window.addEventListener('resize', placer);
		voile.addEventListener('click', finir);
		document.addEventListener('keydown', function echap(ev) { if (ev.key === 'Escape' && tutoEnCours) { finir(); document.removeEventListener('keydown', echap); } });
		setTimeout(montrer, 600);
	};

	var attente = null;
	function planifier() {
		if (attente) return;
		attente = setTimeout(function () { attente = null; try { accueil(); } catch (e) { /* rien */ } }, 150);
	}
	new MutationObserver(planifier).observe(document.documentElement, { childList: true, subtree: true });
	planifier();
})();

// Listes des raccourcis de la zone de saisie : une liste = un usage, sans doublons. Open WebUI 0.13 montre
// / = commandes + modeles de demande + skills, # = dossiers + connaissances + fichiers, @ = les memes + modeles.
// On garde : / modeles de demande, $ skills, # dossiers + connaissances + fichiers (sans les fichiers internes
// des skills), @ agents. Les autres sections sont masquees (classe ustack-masque) ; si la recherche ne trouve
// plus rien de visible, la liste d'origine revient en entier. La selection clavier (data-selected) est decalee
// sur la premiere entree visible, sinon Entree choisirait une entree cachee.
(function () {
	'use strict';
	if (window.__ustackListes) return;
	window.__ustackListes = true;

	var SECTIONS = {
		folders: 'dossiers', dossiers: 'dossiers', knowledge: 'connaissances', connaissances: 'connaissances',
		files: 'fichiers', fichiers: 'fichiers', models: 'modeles', 'modèles': 'modeles', prompts: 'prompts',
		skills: 'skills', commands: 'commandes', commandes: 'commandes'
	};
	var GARDER = {
		'/': { prompts: 1 },
		'$': { skills: 1 },
		'#': { dossiers: 1, connaissances: 1, fichiers: 1 },
		'@': { modeles: 1 }
	};
	var INTERNE = /--(SKILL|LICENSE|SOURCE|references)\b|--SKILL\.md$/i; // documents des skills et des bases

	function declencheur() {
		var saisie = document.getElementById('chat-input'), s = window.getSelection();
		if (!saisie || !s || !s.rangeCount || !saisie.contains(s.anchorNode)) return null;
		var n = s.anchorNode;
		var t = (n.nodeType === 3 ? n.nodeValue : n.textContent || '').slice(0, n.nodeType === 3 ? s.anchorOffset : undefined);
		var m = t.match(/(?:^|\s)([\/$#@])[^\s]*$/);
		return m ? m[1] : null;
	}

	function listes() {
		return [].filter.call(document.querySelectorAll('div.overflow-y-auto'), function (d) {
			return d.offsetParent && d.querySelector(':scope > div.app-muted') && d.querySelector('button');
		});
	}

	var ajuste = false;
	function filtrer() {
		var c = declencheur(), garder = c && GARDER[c];
		listes().forEach(function (liste) {
			var section = null, visibles = 0, enfants = liste.children, i, e, cle;
			for (i = 0; i < enfants.length; i++) {
				e = enfants[i];
				if (e.matches('div.app-muted') && !e.querySelector('button')) {
					cle = SECTIONS[(e.textContent || '').trim().toLowerCase()] || null;
					section = cle;
					e.classList.toggle('ustack-masque', !!(garder && !garder[cle]));
					continue;
				}
				var cacher = !!(garder && (!garder[section] || (section === 'fichiers' && INTERNE.test(e.textContent || ''))));
				e.classList.toggle('ustack-masque', cacher);
				if (!cacher) visibles++;
			}
			if (garder && !visibles) { // rien a montrer : on rend la liste d'origine plutot qu'une liste vide
				for (i = 0; i < enfants.length; i++) enfants[i].classList.remove('ustack-masque');
				return;
			}
			if (ajuste) return;
			var sel = liste.querySelector('[data-selected="true"]');
			if (sel && sel.closest('.ustack-masque')) {
				ajuste = true;
				var saisie = document.getElementById('chat-input'), n = 0;
				// une fleche a la fois : Open WebUI met data-selected a jour au rendu suivant, pas tout de suite
				(function descendre() {
					saisie.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowDown', code: 'ArrowDown', keyCode: 40, which: 40, bubbles: true, cancelable: true }));
					setTimeout(function () {
						var s2 = liste.isConnected && liste.querySelector('[data-selected="true"]');
						if (s2 && s2.closest('.ustack-masque') && ++n < 120) { descendre(); return; }
						ajuste = false;
						if (s2) s2.scrollIntoView({ block: 'nearest' });
					}, 16);
				})();
			}
		});
	}

	var prevu = false;
	new MutationObserver(function () {
		if (prevu) return;
		prevu = true;
		requestAnimationFrame(function () { prevu = false; try { filtrer(); } catch (e) { /* rien */ } });
	}).observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ['data-selected'] });
})();

// ---------------------------------------------------------------- bouton « Reformuler » (a cote du micro)
// Remet au propre le texte de la zone de saisie (dictee a la voix : mots ecorches, repetitions, hesitations) avec
// l'agent interne « reformulation » (openwebui-agents/reformulation, cache du selecteur). Rien n'est envoye dans la
// conversation : le texte reformule remplace celui de la zone de saisie, et un second clic l'annule.
(function () {
	'use strict';
	if (window.__ustackReformuler) return;
	window.__ustackReformuler = true;
	var MODELE = 'reformulation';
	var ICONE = '<svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="1.6" stroke="currentColor" class="size-5" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="M9.813 15.904 9 18.75l-.813-2.846a4.5 4.5 0 0 0-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 0 0 3.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 0 0 3.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 0 0-3.09 3.09ZM18.259 8.715 18 9.75l-.259-1.035a3.375 3.375 0 0 0-2.455-2.456L14.25 6l1.036-.259a3.375 3.375 0 0 0 2.455-2.456L18 2.25l.259 1.035a3.375 3.375 0 0 0 2.456 2.456L21.75 6l-1.035.259a3.375 3.375 0 0 0-2.456 2.456ZM16.894 20.567 16.5 21.75l-.394-1.183a2.25 2.25 0 0 0-1.423-1.423L13.5 18.75l1.183-.394a2.25 2.25 0 0 0 1.423-1.423l.394-1.183.394 1.183a2.25 2.25 0 0 0 1.423 1.423l1.183.394-1.183.394a2.25 2.25 0 0 0-1.423 1.423Z"/></svg>';
	var ANNULER = '<svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="1.6" stroke="currentColor" class="size-5" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="M9 15 3 9m0 0 6-6M3 9h12a6 6 0 0 1 0 12h-3"/></svg>';
	var AIDE = 'Reformuler : remettre au propre le texte dicté (mots mal compris, répétitions, phrases)';
	var avant = null;        // texte d'origine, tant que l'annulation est possible
	var occupe = false;
	var rappel = null;

	function saisie() { return document.getElementById('chat-input'); }
	function jeton() { try { return localStorage.getItem('token') || ''; } catch (e) { return ''; } }
	function lire() {
		var s = saisie();
		if (!s) return '';
		var ps = s.querySelectorAll('p');
		var t = ps.length ? [].map.call(ps, function (p) { return p.innerText.replace(/​/g, ''); }).join('\n') : s.innerText;
		return t.replace(/\n{3,}/g, '\n\n').trim();
	}
	// ProseMirror : on selectionne tout puis on « colle » le texte (conserve les paragraphes, annulable avec Ctrl+Z).
	function ecrire(texte) {
		var s = saisie();
		if (!s) return;
		s.focus();
		document.execCommand('selectAll', false, null);
		// ProseMirror lit sa propre selection, synchronisee avec celle du navigateur un instant plus tard
		setTimeout(function () {
			var dt = new DataTransfer();
			dt.setData('text/plain', texte);
			s.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true }));
		}, 60);
	}
	function bouton() { return document.getElementById('ustack-reformuler'); }
	function peindre(etat, message) {
		var b = bouton();
		if (!b) return;
		b.className = (b.getAttribute('data-base') || '') + ' ustack-reformuler' + (etat ? ' ustack-' + etat : '');
		b.innerHTML = etat === 'annuler' ? ANNULER : ICONE;
		b.title = message || (etat === 'annuler' ? 'Annuler la reformulation (revenir au texte dicté)' : AIDE);
		b.setAttribute('aria-label', b.title);
	}
	function oublier() { avant = null; if (rappel) { clearTimeout(rappel); rappel = null; } if (!occupe) peindre(''); }
	function signaler(etat, message) {
		peindre(etat, message);
		setTimeout(function () { if (!occupe && avant === null) peindre(''); }, 3500);
	}
	function appeler(texte, deuxieme) {
		return fetch('/api/chat/completions', {
			method: 'POST',
			headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + jeton() },
			body: JSON.stringify({ model: MODELE, stream: false, messages: [{ role: 'user', content: '<texte>\n' + texte + '\n</texte>' }] })
		}).then(function (r) {
			if (r.status === 400 && !deuxieme) { // le modele n'est pas encore dans la liste de cette session : on la recharge
				return fetch('/api/models', { headers: { 'Authorization': 'Bearer ' + jeton() } }).then(function () { return appeler(texte, true); });
			}
			if (!r.ok) throw new Error('HTTP ' + r.status);
			return r.json();
		});
	}
	function cliquer(e) {
		e.preventDefault(); e.stopPropagation();
		if (occupe) return;
		if (avant !== null) { // annulation
			var origine = avant;
			avant = null;
			ecrire(origine);
			peindre('');
			return;
		}
		var texte = lire();
		if (!texte) { signaler('vide', 'Rien à reformuler : dictez ou écrivez d’abord un texte'); return; }
		occupe = true;
		peindre('attente', 'Reformulation en cours…');
		appeler(texte, false).then(function (rep) {
			var t = rep && rep.choices && rep.choices[0] && rep.choices[0].message && rep.choices[0].message.content;
			t = (t || '').replace(/^\s*<texte>\s*/i, '').replace(/\s*<\/texte>\s*$/i, '').trim();
			if (!t) throw new Error('réponse vide');
			if (lire() !== texte) { occupe = false; peindre(''); return; } // l'utilisateur a modifié le texte entre-temps : on n'écrase rien
			avant = texte;
			ecrire(t);
			occupe = false;
			peindre('annuler');
			rappel = setTimeout(oublier, 60000);
		}).catch(function () {
			occupe = false;
			signaler('erreur', 'La reformulation a échoué, réessayez dans un instant');
		});
	}
	function installer() {
		var micro = document.getElementById('voice-input-button');
		var ancre = micro || document.getElementById('send-message-button');
		if (!ancre) return;
		var existant = bouton();
		var enveloppe = micro && micro.parentNode && micro.parentNode.children.length === 1 && micro.parentNode.id !== 'message-input-container' ? micro.parentNode : ancre;
		if (existant && existant.parentNode === enveloppe.parentNode) return;
		if (existant) existant.parentNode.removeChild(existant);
		var b = document.createElement('button');
		b.type = 'button';
		b.id = 'ustack-reformuler';
		b.setAttribute('data-base', micro ? micro.className : '');
		b.addEventListener('click', cliquer);
		enveloppe.parentNode.insertBefore(b, enveloppe);
		peindre(avant !== null ? 'annuler' : '');
	}
	// Toute frappe de l'utilisateur apres une reformulation rend l'annulation sans objet (Ctrl+Z reste possible).
	document.addEventListener('input', function (e) {
		if (avant !== null && e.target && e.target.id === 'chat-input' && !occupe && e.isTrusted) oublier();
	}, true);
	var prevu = false;
	new MutationObserver(function () {
		if (prevu) return;
		prevu = true;
		setTimeout(function () { prevu = false; try { installer(); } catch (e) { /* rien */ } }, 150);
	}).observe(document.documentElement, { childList: true, subtree: true });
})();

// ------------------------------------------------------------------------------------------------
// Vitesse de lecture des audios (x1, x1,5, x2, x3) : les reponses lues a voix haute (bouton « Lire a voix haute »),
// les sons et les voix generes par les outils. Une pastille apparait en bas a droite PENDANT qu'un audio joue ;
// le choix est conserve dans ce navigateur (localStorage « ustackVitesseAudio ») et reapplique a chaque lecture.
// Tant que l'utilisateur n'a rien choisi, rien n'est modifie (le reglage « vitesse de lecture » d'Open WebUI reste
// seul maitre). Mecanisme : HTMLMediaElement.play est enveloppe (les audios de la lecture a voix haute sont des
// objets Audio hors page : on ne peut pas les trouver autrement). La hauteur de la voix est conservee.
// Bouton PAUSE / REPRENDRE dans la meme pastille (Open WebUI n'offre que « arreter ») : utile pour un long texte lu a
// voix haute (conduite, interruption). La pastille reste affichee pendant la pause (✕ pour la fermer).
(function () {
	'use strict';
	if (window.__ustackVitesse) return;
	window.__ustackVitesse = true;
	var CLE = 'ustackVitesseAudio';
	var CHOIX = [[1, '1×'], [1.5, '1,5×'], [2, '2×'], [3, '3×']];
	var suivis = [];
	var pastille = null;
	var cache = null;
	var enPause = null;  // l'audio que l'utilisateur a mis en pause avec notre bouton

	function choisie() {
		try {
			var v = parseFloat(localStorage.getItem(CLE));
			return v >= 0.5 && v <= 4 ? v : null;
		} catch (e) { return null; }
	}
	function appliquer(a) {
		var v = choisie();
		if (v === null || a.playbackRate === v) return;
		try {
			a.defaultPlaybackRate = v;
			a.playbackRate = v;
			if ('preservesPitch' in a) a.preservesPitch = true;
		} catch (e) { /* rien */ }
	}
	function joue(a) { return !a.paused && !a.ended && a.readyState > 0; }
	function actuelle() {
		for (var i = 0; i < suivis.length; i++) if (joue(suivis[i])) return suivis[i];
		return null;
	}
	function visible() {
		var a = actuelle();
		if (a) return a;
		return enPause && !enPause.ended ? enPause : null;
	}
	function style() {
		if (document.getElementById('ustack-vitesse-style')) return;
		var st = document.createElement('style');
		st.id = 'ustack-vitesse-style';
		st.textContent = '#ustack-vitesse{position:fixed;right:18px;bottom:96px;z-index:60;display:flex;align-items:center;gap:2px;' +
			'padding:4px 6px;border-radius:999px;background:rgba(30,30,30,.92);color:#fff;font:600 12px/1 system-ui,sans-serif;' +
			'box-shadow:0 2px 10px rgba(0,0,0,.35);user-select:none}' +
			'#ustack-vitesse span{opacity:.7;margin:0 4px 0 6px;font-weight:500}' +
			'#ustack-vitesse button{border:0;background:transparent;color:inherit;font:inherit;padding:6px 8px;border-radius:999px;cursor:pointer}' +
			'#ustack-vitesse button:hover{background:rgba(255,255,255,.15)}' +
			'#ustack-vitesse button[aria-pressed=true]{background:#3dbb63;color:#fff}';
		document.head.appendChild(st);
	}
	function peindre() {
		var a = visible();
		if (!a) {
			if (pastille && !cache) cache = setTimeout(function () {  // delai : la lecture a voix haute enchaine des morceaux
				cache = null;
				if (!visible() && pastille) { pastille.remove(); pastille = null; }
			}, 700);
			return;
		}
		if (cache) { clearTimeout(cache); cache = null; }
		style();
		if (!pastille) {
			pastille = document.createElement('div');
			pastille.id = 'ustack-vitesse';
			pastille.setAttribute('role', 'group');
			pastille.setAttribute('aria-label', 'Vitesse de lecture');
			var bp = document.createElement('button');
			bp.type = 'button';
			bp.setAttribute('data-pause', '1');
			bp.addEventListener('click', function () {
				var c = actuelle();
				if (c) {  // en lecture -> pause
					enPause = c;
					try { c.pause(); } catch (e) { /* rien */ }
				} else if (enPause) {  // en pause -> reprise
					var e2 = enPause;
					enPause = null;
					try { var r = e2.play(); if (r && r.catch) r.catch(function () { /* rien */ }); } catch (e) { /* rien */ }
				}
				peindre();
			});
			pastille.appendChild(bp);
			var t = document.createElement('span');
			t.textContent = 'Vitesse';
			pastille.appendChild(t);
			CHOIX.forEach(function (c) {
				var b = document.createElement('button');
				b.type = 'button';
				b.setAttribute('data-v', c[0]);
				b.textContent = c[1];
				b.addEventListener('click', function () {
					try { localStorage.setItem(CLE, String(c[0])); } catch (e) { /* rien */ }
					suivis.forEach(appliquer);
					peindre();
				});
				pastille.appendChild(b);
			});
			var bx = document.createElement('button');
			bx.type = 'button';
			bx.setAttribute('aria-label', 'Fermer');
			bx.title = 'Fermer (la lecture reste en pause)';
			bx.textContent = '✕';
			bx.style.opacity = '.6';
			bx.addEventListener('click', function () {
				if (!actuelle()) enPause = null;
				if (pastille) { pastille.remove(); pastille = null; }
			});
			pastille.appendChild(bx);
			document.body.appendChild(pastille);
		}
		var bpause = pastille.querySelector('button[data-pause]');
		if (bpause) {
			var lit = !!actuelle();
			bpause.textContent = lit ? '⏸ Pause' : '▶ Reprendre';
			bpause.setAttribute('aria-label', lit ? 'Mettre la lecture en pause' : 'Reprendre la lecture');
			bpause.style.background = lit ? 'transparent' : '#3dbb63';
		}
		var courante = Math.round(a.playbackRate * 100) / 100;
		Array.prototype.forEach.call(pastille.querySelectorAll('button[data-v]'), function (b) {
			b.setAttribute('aria-pressed', parseFloat(b.getAttribute('data-v')) === courante ? 'true' : 'false');
		});
	}
	function suivre(a) {
		if (suivis.indexOf(a) >= 0) return;
		suivis.push(a);
		['play', 'playing', 'pause', 'ended', 'emptied', 'ratechange'].forEach(function (n) {
			a.addEventListener(n, function (e) {
				if (n === 'ratechange' || n === 'playing') appliquer(a);  // Open WebUI remet sa propre vitesse a chaque morceau
				if (enPause && ((n === 'playing' && a !== enPause) || ((n === 'ended' || n === 'emptied') && a === enPause))) enPause = null;
				if (n === 'playing' && a === enPause) enPause = null;
				peindre();
			});
		});
		if (suivis.length > 40) suivis = suivis.filter(joue).concat([a]);  // ne pas garder les anciens objets Audio
	}
	var jouer = HTMLMediaElement.prototype.play;
	HTMLMediaElement.prototype.play = function () {
		try {
			if (this instanceof HTMLAudioElement) { suivre(this); appliquer(this); }
		} catch (e) { /* rien */ }
		return jouer.apply(this, arguments);
	};
})();
