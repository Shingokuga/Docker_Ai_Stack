// test-interface.mjs — execute DANS l'image Playwright (Chromium sans ecran) par scripts/test-interface.py.
// Pilote Chromium en CDP brut (aucun paquet npm) et verifie que openwebui-ui/loader.js fonctionne encore
// avec la version d'Open WebUI en place : boutons poses, menu Image, raccourci, filter_ids ajoutes a l'envoi
// (requete interceptee : rien n'est genere), entrees d'outils lisibles.
// Entree : URL_OI, JWT. Sortie : une ligne JSON par controle {ok, nom, detail}, puis FIN.
import { spawn } from 'node:child_process';
import { readdirSync, existsSync } from 'node:fs';

const { URL_OI, JWT, SANS_IMAGE } = process.env;  // SANS_IMAGE=1 : VM sans GPU, pas de ComfyUI ni de bouton Image
const attendre = (ms) => new Promise((r) => setTimeout(r, ms));
const resultat = (ok, nom, detail = '') => console.log(JSON.stringify({ ok, nom, detail }));

function chromium() {
	for (const d of readdirSync('/ms-playwright')) {
		if (!d.startsWith('chromium_headless_shell')) continue;
		const p = `/ms-playwright/${d}/chrome-headless-shell-linux64/chrome-headless-shell`;
		if (existsSync(p)) return p;
	}
	throw new Error('chrome-headless-shell introuvable dans /ms-playwright');
}

const chrome = spawn(chromium(), ['--remote-debugging-port=9223', '--no-sandbox', '--window-size=1400,1000', 'about:blank'], { stdio: 'ignore' });
let ws;
for (let i = 0; i < 75 && !ws; i++) {
	await attendre(200);
	try { ws = (await (await fetch('http://127.0.0.1:9223/json/version')).json()).webSocketDebuggerUrl; } catch { /* pas encore pret */ }
}
const s = new WebSocket(ws);
await new Promise((r) => (s.onopen = r));
let id = 0;
const attente = {};
const ecouteurs = [];
s.onmessage = (m) => {
	const d = JSON.parse(m.data);
	if (d.id && attente[d.id]) { d.error ? attente[d.id][1](new Error(JSON.stringify(d.error))) : attente[d.id][0](d.result); delete attente[d.id]; }
	else if (d.method) ecouteurs.forEach((f) => f(d));
};
const call = (method, params = {}, sessionId) => new Promise((ok, ko) => { const i = ++id; attente[i] = [ok, ko]; s.send(JSON.stringify({ id: i, method, params, sessionId })); });

let code = 0;
try {
	const { targetId } = await call('Target.createTarget', { url: 'about:blank' });
	const { sessionId } = await call('Target.attachToTarget', { targetId, flatten: true });
	const ev = async (e) => {
		const r = await call('Runtime.evaluate', { expression: e, returnByValue: true, awaitPromise: true }, sessionId);
		if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
		return r.result.value;
	};
	const touche = (code, key) => ['keyDown', 'keyUp'].reduce((p, type) => p.then(() => call('Input.dispatchKeyEvent', { type, modifiers: 1 | 8, code, key, windowsVirtualKeyCode: key.toUpperCase().charCodeAt(0) }, sessionId)), Promise.resolve());

	await call('Page.navigate', { url: URL_OI + '/auth' }, sessionId);
	await attendre(2500);
	await ev(`localStorage.setItem('token', ${JSON.stringify(JWT)}); 1`);
	await call('Page.navigate', { url: URL_OI + '/' }, sessionId);
	let pose = false;
	for (let i = 0; i < 60 && !pose; i++) { await attendre(500); pose = await ev(`!!document.getElementById('ustack-boutons')`); }

	resultat(await ev(`!!window.__ustackBoutons`), 'loader.js charge par Open WebUI');
	resultat(pose, 'rangee de boutons posee sous la zone de saisie', pose ? '' : 'structure de la page changee ? (#input-menu-button, div.self-end)');
	await attendre(1500); // /api/models a repondu : seuls les boutons dont le filtre existe restent visibles
	const visibles = await ev(`[...document.querySelectorAll('[data-ustack]')].filter(b => b.style.display !== 'none').map(b => b.dataset.ustack)`);
	const attendus = SANS_IMAGE ? ['document', 'web', 'code'] : ['image', 'document', 'web', 'code'];
	const manquants = attendus.filter((k) => !visibles.includes(k));
	resultat(manquants.length === 0, 'boutons visibles', visibles.join(', ') + (manquants.length ? ' ; manquent : ' + manquants.join(', ') : ''));

	const deborde = await ev(`(function () { var z = document.getElementById('ustack-boutons').parentNode; return z.scrollWidth > z.clientWidth + 1 ? z.scrollWidth + ' > ' + z.clientWidth : ''; })()`);
	resultat(!deborde, 'rangee entierement visible (fenetre de 1400 px)', deborde ? 'deborde : ' + deborde + ' px' : '');

	// Menu Image : 4 formats, choix Paysage (sans GPU : pas de bouton Image, controle ignore)
	if (!SANS_IMAGE) {
		await ev(`document.querySelector('[data-ustack="image"]').click(), 1`);
		await attendre(300);
		const items = await ev(`[...document.querySelectorAll('#ustack-menu button')].map(b => b.textContent)`);
		resultat(items.length === 4, 'menu Image : formats', items.join(', '));
		await ev(`[...document.querySelectorAll('#ustack-menu button')].filter(b => /Paysage/.test(b.textContent))[0].click(), 1`);
		await attendre(200);
		const libelle = await ev(`document.querySelector('[data-ustack="image"]').textContent.trim()`);
		resultat(/16:9/.test(libelle), 'Image paysage allume', libelle);
	}

	// Raccourci Alt+Maj+W : Recherche web
	await ev(`(document.getElementById('chat-input') || document.body).focus(), 1`);
	await touche('KeyW', 'W');
	await attendre(200);
	const web = await ev(`document.querySelector('[data-ustack="web"]').getAttribute('aria-pressed')`);
	resultat(web === 'true', 'raccourci Alt+Maj+W', 'aria-pressed=' + web);

	// Envoi : la requete est interceptee (Fetch), on lit filter_ids, on repond nous-memes : rien n'est genere
	await call('Fetch.enable', { patterns: [{ urlPattern: '*api/chat/completions*', requestStage: 'Request' }] }, sessionId);
	const corps = new Promise((ok) => {
		ecouteurs.push(async (d) => {
			if (d.method !== 'Fetch.requestPaused') return;
			ok(d.params.request.postData || '');
			await call('Fetch.fulfillRequest', { requestId: d.params.requestId, responseCode: 200, responseHeaders: [{ name: 'Content-Type', value: 'application/json' }], body: Buffer.from('{}').toString('base64') }, sessionId);
		});
	});
	ev(`fetch('/api/chat/completions', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ model: 'test', messages: [] }) }).then(() => 1)`).catch(() => {});
	const envoye = await Promise.race([corps, attendre(8000).then(() => null)]);
	let ids = [];
	try { ids = JSON.parse(envoye).filter_ids || []; } catch { /* rien */ }
	resultat((SANS_IMAGE || ids.includes('bouton_image_paysage')) && ids.includes('bouton_recherche_web'), 'filter_ids ajoutes a l\'envoi', ids.join(', ') || 'aucun');
	await attendre(300);
	const eteints = await ev(`[...document.querySelectorAll('[data-ustack]')].every(b => b.getAttribute('aria-pressed') !== 'true')`);
	resultat(eteints, 'boutons eteints apres l\'envoi');

	// Entrees d'outils : un appel factice avec la structure d'Open WebUI 0.13.5
	const rendu = await ev(`(function () {
		var d = document.createElement('div'); d.id = 'test-tool-call';
		d.innerHTML = '<div><span>tasks</span> <span></span></div><pre></pre>';
		var val = d.querySelector('div span:last-child');
		val.textContent = JSON.stringify([{ description: 'Scene 1', prompt: 'ligne 1\\nligne 2' }, { description: 'Scene 2', prompt: 'x' }]);
		d.querySelector('pre').textContent = JSON.stringify({ note: 'n', results: [{ description: 'Scene 1', result: 'fait' }] }, null, 2);
		document.body.appendChild(d);
		window.__ustackRendreEntrees();
		var r = { cartes: d.querySelectorAll('.ustack-carte').length, cache: val.style.display, texte: (d.querySelector('.ustack-carte-texte') || {}).textContent };
		d.parentNode.removeChild(d);
		return r;
	})()`);
	resultat(rendu.cartes === 3 && rendu.cache === 'none' && rendu.texte === 'ligne 1\nligne 2', 'entrees et sorties d\'outils lisibles', JSON.stringify(rendu));

	// Erreurs : un bloc d'erreur factice avec la structure d'Open WebUI 0.13.5 (icone + Markdown)
	const err = await ev(`(function () {
		var c = document.createElement('div'); c.id = 'response-content-container';
		c.innerHTML = '<div><svg></svg><div class="markdown-prose"><p></p><p></p></div></div>';
		var p = c.querySelectorAll('p');
		p[0].textContent = 'litellm.InternalServerError: OpenAIException - Connection error.';
		p[1].textContent = "LiteLLM: model group 'chat' failed. Fallback to inkling also failed.";
		document.body.appendChild(c);
		window.__ustackRendreErreurs(true);
		var e = c.querySelector('.ustack-erreur');
		var r = { titre: e ? e.querySelector('.ustack-erreur-titre').textContent : '', cache: c.querySelector('.markdown-prose').style.display,
			details: !!(e && e.querySelector('details')) };
		c.parentNode.removeChild(c);
		return r;
	})()`);
	resultat(/indisponible/.test(err.titre) && err.cache === 'none' && err.details, 'erreurs en francais clair (details pour l\'admin)', JSON.stringify(err));

	// Menu « ? » : aide, mes images (et liens d'administration pour un administrateur)
	const aide = await ev(`(function () {
		var b = document.getElementById('ustack-aide-btn'); if (!b) return { present: false, liens: [] };
		b.click();
		var liens = [].map.call(document.querySelectorAll('#ustack-aide-menu a'), function (a) { return a.textContent; });
		return { present: true, liens: liens };
	})()`);
	resultat(aide.present && aide.liens.includes('Guide d\u2019utilisation') && aide.liens.includes('Mes images'), 'menu « ? » : aide et mes images', JSON.stringify(aide));
	const pages = await ev(`Promise.all(['/static/aide.html', '/static/mes-images.html'].map(function (u) { return fetch(u).then(function (r) { return r.status; }); }))`);
	resultat(pages.every((c) => c === 200), 'pages aide.html et mes-images.html servies', pages.join(', '));
} catch (e) {
	resultat(false, 'execution du test', e.message);
	code = 1;
}
console.log('FIN');
chrome.kill();
process.exit(code);
