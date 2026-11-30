// Stack universelle \u2014 boutons d'outils sous la zone de saisie d'Open WebUI.
//
// Open WebUI charge /static/loader.js sur chaque page (fichier vide d'origine, prevu pour du JavaScript
// personnalise). Celui-ci est monte par docker-compose.yml a la SOURCE (/app/build/static/loader.js) :
// au demarrage, Open WebUI vide son dossier static et le recopie depuis la source.
//
// Boutons, juste apres le \u00ab + \u00bb : Image, Modifier l'image, Document (Word / PDF / Excel / PowerPoint),
// Recherche web, Interpreteur de code. Un bouton allume IMPOSE son outil pour le message envoye, puis
// s'eteint. Mecanisme : a l'envoi (POST /api/chat/completions), l'identifiant du filtre activable du
// bouton (openwebui-tools/bouton_outil.py, installe sous bouton_image, bouton_word...) est ajoute a
// \u00ab filter_ids \u00bb ; c'est le serveur qui ajoute l'outil et donne la consigne au modele. Un bouton n'est
// montre que si son filtre existe pour le modele choisi (service actif). Sans ce script, les memes
// filtres restent dans \u00ab + \u00bb > Integrations.
//
// JavaScript simple (pas de syntaxe recente) pour les anciens navigateurs. Version : 1.0.0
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
		code: 'M17.25 6.75 22.5 12l-5.25 5.25m-10.5 0L1.5 12l5.25-5.25m7.5-3-4.5 16.5'
	};

	// cle : identifiant du bouton ; filtres : identifiants des filtres (un seul, sauf Document : un par format)
	var BOUTONS = [
		{ cle: 'image', nom: 'Image', icone: 'image', filtres: { '': 'bouton_image' }, aide: 'Cr\u00e9er une image \u00e0 partir du message' },
		{ cle: 'modifier', nom: "Modifier l'image", icone: 'modifier', filtres: { '': 'bouton_modifier_image' }, aide: 'Modifier la derni\u00e8re image de la conversation selon le message' },
		{ cle: 'document', nom: 'Document', icone: 'document', aide: 'Produire la r\u00e9ponse dans un fichier',
			filtres: { word: 'bouton_word', pdf: 'bouton_pdf', excel: 'bouton_excel', powerpoint: 'bouton_powerpoint' },
			formats: [['word', 'Word'], ['pdf', 'PDF'], ['excel', 'Excel'], ['powerpoint', 'PowerPoint']] },
		{ cle: 'web', nom: 'Recherche web', icone: 'web', filtres: { '': 'bouton_recherche_web' }, aide: 'Chercher sur internet avant de r\u00e9pondre' },
		{ cle: 'code', nom: 'Code', icone: 'code', filtres: { '': 'bouton_code' }, aide: "Utiliser l'interpr\u00e9teur de code (Python)" }
	];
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
		'@media (max-width:640px){.ustack-btn .ustack-txt{display:none}.ustack-btn{padding:0 7px}}';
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
	// un bouton est montre si au moins un de ses filtres existe pour le modele choisi
	function disponible(b) {
		if (!modelesCharges) return true;
		var f = filtresModeles[modeleChoisi()] || {};
		for (var k in b.filtres) { if (f[b.filtres[k]]) return true; }
		return false;
	}
	function formatsDisponibles(b) {
		var f = filtresModeles[modeleChoisi()] || {};
		return b.formats.filter(function (x) { return !modelesCharges || f[b.filtres[x[0]]]; });
	}

	// ------------------------------------------------------------ boutons
	function libelle(b) {
		if (b.formats && etat[b.cle]) {
			for (var i = 0; i < b.formats.length; i++) if (b.formats[i][0] === etat[b.cle]) return b.formats[i][1];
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
	}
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
		el.title = b.aide;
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
		setTimeout(function () { prevu = false; installer(); peindreTout(); }, 120);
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

	installer();
	chargerModeles();
	setTimeout(chargerModeles, 4000); // apres la connexion, le jeton n'existe parfois pas encore au chargement
})();
